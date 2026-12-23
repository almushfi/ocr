"""Convenient development entry point for the SERA OCR web application."""


def main() -> None:
    from sera_ocr.cli import api

    api()


if __name__ == "__main__":
    main()
