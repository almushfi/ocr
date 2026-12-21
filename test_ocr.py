from paddleocr import PaddleOCR

ocr = PaddleOCR(
    ocr_version="PP-OCRv6",
    device="cpu",
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False
)

results = ocr.predict("document.jpg")

for result in results:
    result.print()
    result.save_to_img("output")  
    result.save_to_json("output")  