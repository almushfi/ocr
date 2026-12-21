import pytest
from sera_ocr.evaluation.metrics import detection_metrics,edit_distance,operational_metrics,polygon_iou,recognition_metrics

def test_independently_checked_recognition_metrics():
    assert edit_distance('kitten','sitting')==3
    metrics=recognition_metrics([('abc','adc'),('hello world','hello word')])
    assert metrics['cer']==pytest.approx(2/14)
    assert metrics['wer']==pytest.approx(2/3)
    assert metrics['exact_match_accuracy']==0
    assert metrics['normalized_edit_distance']==pytest.approx(((2/3)+(10/11))/2)
    assert metrics['character_errors']['substitution:b->d']==1
    assert recognition_metrics([('abc','adc'),('hello world','hello word')])==metrics

def test_independently_checked_polygon_and_detection_metrics():
    square=[[0,0],[10,0],[10,10],[0,10]];half=[[5,0],[15,0],[15,10],[5,10]]
    assert polygon_iou(square,half)==pytest.approx(1/3)
    metrics=detection_metrics([([square],[square,half]),([square],[])])
    assert metrics['precision']==pytest.approx(.5);assert metrics['recall']==pytest.approx(.5);assert metrics['hmean']==pytest.approx(.5)

def test_operational_metrics_are_measured_inputs_not_confidence():
    metrics=operational_metrics([10,20,30],1000,{'cpu_utilization_percent':25,'peak_memory_bytes':500,'gpu_utilization_percent':None})
    assert metrics['average_inference_latency_ms']==20;assert metrics['p50_latency_ms']==20;assert metrics['p95_latency_ms']==20;assert 'confidence' not in metrics
