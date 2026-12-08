from pathlib import Path

from PIL import Image as PILImage

from incident_analyst.reporting.pdf import build_project_pdf


def test_build_pdf_with_cyrillic_and_embedded_image(tmp_path: Path) -> None:
    img_path = tmp_path / "sample.png"
    PILImage.new("RGB", (200, 100), color=(37, 99, 235)).save(img_path)

    md_path = tmp_path / "report.md"
    md_path.write_text(
        "# Отчёт Incident Analyst\n\n"
        "## 1. Проверка кириллицы\n"
        "Система анализа инцидентов работает локально.\n\n"
        "![Пример диаграммы](sample.png)\n",
        encoding="utf-8",
    )
    pdf_path = tmp_path / "report.pdf"
    built = build_project_pdf(md_path, pdf_path)
    assert built.exists()
    assert built.stat().st_size > 1000
    assert built.read_bytes().startswith(b"%PDF")
