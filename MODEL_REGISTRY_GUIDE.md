# Evaluation and Model Registry Guide

## Evaluation contract

Register a completed Training Center candidate, then queue evaluation against an available baseline pipeline. Both roles use the same immutable dataset version’s `TEST` samples, preprocessing, evaluator version, aggregation rules, and captured hardware identity. Test data is never used by the training worker.

Recognition metrics use micro-aggregated character and word edit rates, macro exact-match accuracy, and macro normalized edit similarity. Detection uses one-to-one greedy polygon matches at the persisted IoU threshold, then global precision, recall, and Hmean. Operational values come from measured latency/resource inputs; missing CPU/GPU/memory measurements remain null. OCR confidence is never reported as accuracy.

Field and document metrics are omitted when verified field/document labels do not exist. They must not be inferred from OCR output.

## Gates and decisions

Every evaluation request must provide an explicit gate policy. Supported gates cover CER/WER regression tolerance, exact/NED minimums, Hmean regression tolerance, precision/recall minimums, P95 latency ratio, peak-memory ratio, and required smoke success. Thresholds must come from approved business and operational requirements; the application supplies no invented defaults.

An evaluation produces immutable baseline/candidate JSON evidence and a gate decision. Only an `ADMINISTRATOR` can approve or reject an `EVALUATED` version. Approval is impossible unless every configured gate passes. Rejection requires a reason.

## Registry lifecycle

The lifecycle is `REGISTERED → EVALUATING → EVALUATED → APPROVED|REJECTED → ARCHIVED`. `ACTIVE` is reserved for Phase 6 deployment and has no Phase 5 transition or endpoint. Registry artifact keys, checksums, candidate/training/dataset lineage, configurations, and environments are immutable. A candidate can be registered only once and a version path can never be overwritten.

Start the separate evaluation worker with `uv run sera-ocr-evaluation-worker`. The real runtime requires loadable baseline and candidate inference artifacts. If Paddle or approved artifacts are unavailable, keep the integration gate blocked rather than publishing simulated metrics.
