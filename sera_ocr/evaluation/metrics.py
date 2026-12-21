from collections import Counter
from statistics import mean


def edit_distance(reference, hypothesis):
    previous=list(range(len(hypothesis)+1))
    for i,left in enumerate(reference,1):
        current=[i]
        for j,right in enumerate(hypothesis,1):current.append(min(current[-1]+1,previous[j]+1,previous[j-1]+(left!=right)))
        previous=current
    return previous[-1]


def _alignment(reference,hypothesis):
    rows=len(reference)+1;cols=len(hypothesis)+1;dp=[[0]*cols for _ in range(rows)]
    for i in range(rows):dp[i][0]=i
    for j in range(cols):dp[0][j]=j
    for i in range(1,rows):
        for j in range(1,cols):dp[i][j]=min(dp[i-1][j]+1,dp[i][j-1]+1,dp[i-1][j-1]+(reference[i-1]!=hypothesis[j-1]))
    i,j=rows-1,cols-1;ops=[]
    while i or j:
        if i and j and dp[i][j]==dp[i-1][j-1]+(reference[i-1]!=hypothesis[j-1]):ops.append(("match" if reference[i-1]==hypothesis[j-1] else "substitution",reference[i-1],hypothesis[j-1]));i-=1;j-=1
        elif i and dp[i][j]==dp[i-1][j]+1:ops.append(("deletion",reference[i-1],None));i-=1
        else:ops.append(("insertion",None,hypothesis[j-1]));j-=1
    return reversed(ops)


def recognition_metrics(pairs):
    if not pairs:raise ValueError("recognition evaluation requires samples")
    char_errors=char_total=word_errors=word_total=exact=0;normalized=[];analysis=Counter()
    for reference,hypothesis in pairs:
        distance=edit_distance(reference,hypothesis);char_errors+=distance;char_total+=len(reference);words_ref=reference.split();words_hyp=hypothesis.split();word_errors+=edit_distance(words_ref,words_hyp);word_total+=len(words_ref);exact+=reference==hypothesis;normalized.append(1-distance/max(len(reference),len(hypothesis),1))
        for operation,left,right in _alignment(reference,hypothesis):
            if operation!="match":analysis[f"{operation}:{left or '∅'}->{right or '∅'}"]+=1
    cer=char_errors/max(char_total,1);wer=word_errors/max(word_total,1)
    return {"sample_count":len(pairs),"cer":cer,"wer":wer,"exact_match_accuracy":exact/len(pairs),"recognition_accuracy":max(0.0,1-cer),"normalized_edit_distance":mean(normalized),"character_errors":dict(sorted(analysis.items()))}


def polygon_area(points):
    return abs(sum(points[i][0]*points[(i+1)%len(points)][1]-points[(i+1)%len(points)][0]*points[i][1] for i in range(len(points)))/2)


def _inside(point,a,b):return (b[0]-a[0])*(point[1]-a[1])-(b[1]-a[1])*(point[0]-a[0])>=0
def _intersection(p1,p2,a,b):
    x1,y1=p1;x2,y2=p2;x3,y3=a;x4,y4=b;den=(x1-x2)*(y3-y4)-(y1-y2)*(x3-x4)
    if abs(den)<1e-12:return p2
    t=((x1-x3)*(y3-y4)-(y1-y3)*(x3-x4))/den;return [x1+t*(x2-x1),y1+t*(y2-y1)]


def polygon_iou(subject,clip):
    output=[list(p) for p in subject]
    # Normalize clipping polygon counter-clockwise for half-plane testing.
    signed=sum(clip[i][0]*clip[(i+1)%len(clip)][1]-clip[(i+1)%len(clip)][0]*clip[i][1] for i in range(len(clip)))
    clip=list(clip) if signed>=0 else list(reversed(clip))
    for index,a in enumerate(clip):
        b=clip[(index+1)%len(clip)];input_points=output;output=[]
        if not input_points:break
        previous=input_points[-1]
        for current in input_points:
            if _inside(current,a,b):
                if not _inside(previous,a,b):output.append(_intersection(previous,current,a,b))
                output.append(current)
            elif _inside(previous,a,b):output.append(_intersection(previous,current,a,b))
            previous=current
    intersection=polygon_area(output) if len(output)>=3 else 0;union=polygon_area(subject)+polygon_area(clip)-intersection
    return intersection/union if union else 0


def detection_metrics(samples,iou_threshold=.5):
    if not samples:raise ValueError("detection evaluation requires samples")
    tp=fp=fn=0;ious=[]
    for references,predictions in samples:
        candidates=sorted(((polygon_iou(ref,pred),ri,pi) for ri,ref in enumerate(references) for pi,pred in enumerate(predictions)),reverse=True);used_ref=set();used_pred=set()
        for iou,ri,pi in candidates:
            if iou<iou_threshold:break
            if ri not in used_ref and pi not in used_pred:used_ref.add(ri);used_pred.add(pi);ious.append(iou)
        tp+=len(used_ref);fp+=len(predictions)-len(used_pred);fn+=len(references)-len(used_ref)
    precision=tp/(tp+fp) if tp+fp else 0;recall=tp/(tp+fn) if tp+fn else 0
    return {"sample_count":len(samples),"true_positive":tp,"false_positive":fp,"false_negative":fn,"precision":precision,"recall":recall,"hmean":2*precision*recall/(precision+recall) if precision+recall else 0,"mean_matched_iou":mean(ious) if ious else 0,"iou_threshold":iou_threshold}


def operational_metrics(latencies_ms,model_size_bytes,resource_measurements):
    if not latencies_ms:raise ValueError("latency measurements required")
    values=sorted(latencies_ms);percentile=lambda p:values[min(len(values)-1,max(0,int((len(values)-1)*p)))]
    return {"average_inference_latency_ms":mean(values),"p50_latency_ms":percentile(.5),"p95_latency_ms":percentile(.95),"throughput_per_second":1000/mean(values) if mean(values)>0 else None,"model_storage_bytes":model_size_bytes,"cpu_utilization_percent":resource_measurements.get("cpu_utilization_percent"),"peak_memory_bytes":resource_measurements.get("peak_memory_bytes"),"gpu_utilization_percent":resource_measurements.get("gpu_utilization_percent")}
