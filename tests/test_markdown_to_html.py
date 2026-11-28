from app.services.ingestion_workflow.cleaner import clean_paddle_html, markdown_to_html


def test_markdown_structure_becomes_html():
    md = "# Title\n\nIntro text.\n\n## Budget\n\n| Item | Amount |\n|---|---|\n| Total | 42 |\n\n- a\n- b\n"
    html = markdown_to_html(md)
    assert "<h1>Title</h1>" in html and "<h2>Budget</h2>" in html
    assert "<table>" in html and "<td>Total</td>" in html
    assert "<li>a</li>" in html


def test_paddle_html_tables_pass_through():
    md = "Text\n\n<table><tr><td>Paddle</td><td>7</td></tr></table>\n"
    html = clean_paddle_html(markdown_to_html(md))
    assert "<td>Paddle</td>" in html and "<p>Text</p>" in html
