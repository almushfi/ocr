import hashlib
import io
import json
import random
import zipfile
from collections import Counter, defaultdict
from pathlib import PurePosixPath

from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from sera_ocr.annotation.services import role_names
from sera_ocr.domain.enums import AnnotationPurpose, AnnotationRegionStatus, AnnotationState, DatasetSplit, DatasetType, DatasetVersionState, Role
from sera_ocr.persistence.base import utcnow
from sera_ocr.persistence.models import Annotation, AnnotationRevision, Dataset, DatasetEvent, DatasetSample, DatasetVersion, Document, DocumentPage, OcrResult, User


class DatasetError(ValueError): pass
class DatasetPermissionError(PermissionError): pass
class DatasetConflict(DatasetError): pass


def require_manager(user: User):
    if not ({Role.ADMINISTRATOR.value, Role.AI_ENGINEER.value} & role_names(user)):
        raise DatasetPermissionError("AI_ENGINEER or ADMINISTRATOR role required")


def event(session, dataset_id, version_id, user, action, detail=None):
    session.add(DatasetEvent(dataset_id=dataset_id, version_id=version_id, actor_id=user.id, action=action, detail=detail or {}, created_at=utcnow()))


def create_dataset(session: Session, user: User, name: str, description: str | None, dataset_type: str) -> Dataset:
    require_manager(user)
    if dataset_type not in {x.value for x in DatasetType} or not name.strip(): raise DatasetError("valid name and dataset type are required")
    item = Dataset(name=name.strip(), description=description, dataset_type=dataset_type, created_by_id=user.id)
    session.add(item); session.flush(); event(session, item.id, None, user, "DATASET_CREATED", {"type": dataset_type}); session.commit(); session.refresh(item)
    return item


def create_version(session: Session, user: User, dataset: Dataset, seed=42, ratios=(.8, .1, .1)) -> DatasetVersion:
    require_manager(user)
    if any(x < 0 for x in ratios) or abs(sum(ratios) - 1) > 1e-9: raise DatasetError("split ratios must be non-negative and total 1")
    number = (session.scalar(select(func.max(DatasetVersion.version_number)).where(DatasetVersion.dataset_id == dataset.id)) or 0) + 1
    version = DatasetVersion(dataset_id=dataset.id, version_number=number, state=DatasetVersionState.DRAFT, random_seed=seed, train_ratio=ratios[0], validation_ratio=ratios[1], test_ratio=ratios[2], created_by_id=user.id)
    session.add(version); session.flush(); event(session, dataset.id, version.id, user, "VERSION_CREATED", {"version": number, "seed": seed, "ratios": ratios}); session.commit(); session.refresh(version)
    return version


def _context(session, revision_id):
    return session.execute(select(AnnotationRevision, Annotation, OcrResult, DocumentPage, Document).join(Annotation, Annotation.id == AnnotationRevision.annotation_id).join(OcrResult, OcrResult.id == Annotation.source_result_id).join(DocumentPage, DocumentPage.id == OcrResult.page_id).join(Document, Document.id == DocumentPage.document_id).where(AnnotationRevision.id == revision_id).options(selectinload(AnnotationRevision.regions))).one_or_none()


def _hash(text): return hashlib.sha256(text.encode("utf-8")).hexdigest()


def add_revisions(session: Session, user: User, version: DatasetVersion, revision_ids: list[str]) -> int:
    require_manager(user)
    if version.state != DatasetVersionState.DRAFT: raise DatasetConflict("only draft versions accept samples")
    added = 0
    for revision_id in dict.fromkeys(revision_ids):
        row = _context(session, revision_id)
        if not row: raise DatasetError(f"annotation revision not found: {revision_id}")
        revision, annotation, _result, page, document = row
        if annotation.state != AnnotationState.APPROVED or annotation.current_revision_id != revision.id or revision.purpose != AnnotationPurpose.OCR_TRANSCRIPTION:
            raise DatasetError("only current approved OCR_TRANSCRIPTION revisions are eligible")
        normal = sorted((r for r in revision.regions if r.status == AnnotationRegionStatus.NORMAL), key=lambda r: r.sequence)
        if not normal: raise DatasetError("eligible revision has no normal transcription regions")
        kinds = [DatasetType.DETECTION, DatasetType.RECOGNITION] if version.dataset.dataset_type == DatasetType.COMBINED else [version.dataset.dataset_type]
        for kind in kinds:
            if kind == DatasetType.DETECTION:
                label = json.dumps([{"transcription": r.transcription, "points": r.polygon} for r in normal], ensure_ascii=False, separators=(",", ":"))
                candidates = [(None, page.storage_key, page.sha256, label)]
            else:
                if any(not r.crop_storage_key or not r.crop_sha256 for r in normal): raise DatasetError("recognition samples require generated crop artifacts")
                candidates = [(r.id, r.crop_storage_key, r.crop_sha256, r.transcription) for r in normal]
            for region_id, image_key, image_hash, label in candidates:
                exists = session.scalar(select(DatasetSample.id).where(DatasetSample.version_id == version.id, DatasetSample.annotation_revision_id == revision.id, DatasetSample.annotation_region_id == region_id, DatasetSample.sample_kind == kind.value))
                if exists: continue
                session.add(DatasetSample(version_id=version.id, annotation_revision_id=revision.id, annotation_region_id=region_id, document_id=document.id, page_id=page.id, source_group_key=document.id, sample_kind=kind.value, image_storage_key=image_key, image_sha256=image_hash, label_text=label, label_sha256=_hash(label), created_at=utcnow())); added += 1
    version.validation_summary = None
    event(session, version.dataset_id, version.id, user, "SAMPLES_ADDED", {"revision_ids": revision_ids, "sample_count": added}); session.commit()
    return added


def validate_and_split(session: Session, storage, user: User, version: DatasetVersion) -> dict:
    require_manager(user)
    if version.state == DatasetVersionState.PUBLISHED: raise DatasetConflict("published versions are immutable")
    samples = list(session.scalars(select(DatasetSample).where(DatasetSample.version_id == version.id).order_by(DatasetSample.id)))
    errors, image_seen, pair_seen = [], defaultdict(list), defaultdict(list)
    for sample in samples:
        try:
            data = storage.read_bytes(sample.image_storage_key)
            if hashlib.sha256(data).hexdigest() != sample.image_sha256: errors.append(f"image hash mismatch: {sample.id}")
            with Image.open(io.BytesIO(data)) as image: image.verify()
        except Exception as exc: errors.append(f"invalid image {sample.id}: {exc}")
        if _hash(sample.label_text) != sample.label_sha256: errors.append(f"label hash mismatch: {sample.id}")
        try: sample.label_text.encode("utf-8")
        except UnicodeError: errors.append(f"label is not UTF-8: {sample.id}")
        if sample.sample_kind == DatasetType.DETECTION:
            try:
                page = session.get(DocumentPage, sample.page_id)
                labels = json.loads(sample.label_text)
                if not isinstance(labels, list) or not labels: raise ValueError("empty detection label")
                for label in labels:
                    points = label["points"]
                    if len(points) < 4 or any(len(point) != 2 or not (0 <= point[0] <= page.width and 0 <= point[1] <= page.height) for point in points):
                        raise ValueError("polygon outside canonical page bounds")
            except Exception as exc: errors.append(f"invalid detection label {sample.id}: {exc}")
        image_seen[sample.image_sha256].append(sample.id); pair_seen[(sample.image_sha256, sample.label_sha256)].append(sample.id)
    exact = [ids for ids in pair_seen.values() if len(ids) > 1]
    if exact: errors.append("duplicate image/label samples detected")
    groups = defaultdict(list)
    for sample in samples: groups[sample.source_group_key].append(sample)
    if samples and len(groups) < sum(x > 0 for x in (version.train_ratio, version.validation_ratio, version.test_ratio)): errors.append("not enough independent source groups for requested splits")
    if not samples: errors.append("dataset version has no samples")
    if not errors:
        ordered = sorted(groups); random.Random(version.random_seed).shuffle(ordered)
        names = [DatasetSplit.TRAIN.value, DatasetSplit.VALIDATION.value, DatasetSplit.TEST.value]
        ratios = [version.train_ratio, version.validation_ratio, version.test_ratio]
        counts = dict.fromkeys(names, 0); targets = dict(zip(names, [len(samples) * r for r in ratios]))
        for key in ordered:
            eligible = [n for n, r in zip(names, ratios) if r > 0]
            chosen = max(eligible, key=lambda n: (targets[n] - counts[n], -names.index(n)))
            for sample in groups[key]: sample.split = chosen
            counts[chosen] += len(groups[key])
    chars = Counter("".join(s.label_text for s in samples if s.sample_kind == DatasetType.RECOGNITION))
    summary = {"valid": not errors, "errors": errors, "sample_count": len(samples), "source_group_count": len(groups), "exact_duplicates": exact, "duplicate_image_hashes": [ids for ids in image_seen.values() if len(ids) > 1], "character_distribution": dict(sorted(chars.items())), "split_counts": dict(Counter(s.split for s in samples if s.split))}
    version.validation_summary = summary; version.state = DatasetVersionState.VALIDATED if not errors else DatasetVersionState.DRAFT
    event(session, version.dataset_id, version.id, user, "VERSION_VALIDATED", summary); session.commit()
    return summary


def _manifest(version, samples, user):
    return {"schema_version": 1, "dataset_id": version.dataset_id, "dataset_version_id": version.id, "version": version.version_number, "dataset_type": version.dataset.dataset_type, "random_seed": version.random_seed, "ratios": {"train": version.train_ratio, "validation": version.validation_ratio, "test": version.test_ratio}, "created_at": version.created_at.isoformat(), "creator_id": version.created_by_id, "publisher_id": user.id, "export_format": "PaddleOCR", "source_document_ids": sorted({s.document_id for s in samples}), "samples": [{"id": s.id, "annotation_revision_id": s.annotation_revision_id, "annotation_region_id": s.annotation_region_id, "document_id": s.document_id, "page_id": s.page_id, "kind": s.sample_kind, "image_sha256": s.image_sha256, "label_sha256": s.label_sha256, "split": s.split} for s in sorted(samples, key=lambda x: x.id)]}


def publish(session: Session, storage, user: User, version: DatasetVersion):
    require_manager(user)
    if version.state != DatasetVersionState.VALIDATED or not version.validation_summary or not version.validation_summary.get("valid"): raise DatasetConflict("version must pass validation before publication")
    samples = list(session.scalars(select(DatasetSample).where(DatasetSample.version_id == version.id)))
    manifest = _manifest(version, samples, user); manifest_bytes = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    base = f"datasets/{version.dataset_id}/v{version.version_number}"
    manifest_key, manifest_hash = storage.write_bytes(f"{base}/manifest.json", manifest_bytes)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        def write(path, data):
            info = zipfile.ZipInfo(path, (1980, 1, 1, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED; archive.writestr(info, data)
        labels = defaultdict(list)
        for sample in sorted(samples, key=lambda x: (x.sample_kind, x.split or "", x.id)):
            ext = PurePosixPath(sample.image_storage_key).suffix.lower() or ".png"
            folder = "det" if sample.sample_kind == DatasetType.DETECTION else "rec"
            path = f"{folder}/{sample.split.lower()}/images/{sample.id}{ext}"
            write(path, storage.read_bytes(sample.image_storage_key))
            labels[(folder, sample.split)].append(f"{path}\t{sample.label_text}")
        for (folder, split), lines in sorted(labels.items()): write(f"{folder}/{split.lower()}/labels.txt", ("\n".join(lines) + "\n").encode("utf-8"))
        write("manifest.json", manifest_bytes)
    export_key, export_hash = storage.write_bytes(f"{base}/paddleocr.zip", output.getvalue())
    version.manifest_storage_key, version.manifest_sha256 = manifest_key, manifest_hash
    version.export_storage_key, version.export_sha256 = export_key, export_hash
    version.state, version.published_by_id, version.published_at = DatasetVersionState.PUBLISHED, user.id, utcnow()
    event(session, version.dataset_id, version.id, user, "VERSION_PUBLISHED", {"manifest_sha256": manifest_hash, "export_sha256": export_hash}); session.commit(); session.refresh(version)
    return version
