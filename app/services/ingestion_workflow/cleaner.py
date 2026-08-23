from bs4 import BeautifulSoup


def clean_paddle_html(html: str) -> str:
    full_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <title>OCR Document</title>
    </head>
    <body>
    {html}
    </body>
    </html>
    """
    soup = BeautifulSoup(full_html, "html.parser")

    # 1. Remove all image tags
    for img in soup.find_all("img"):
        img.decompose()

    # 2. Remove empty div wrappers left behind
    # Repeat a few times because nested divs can become empty after children are removed
    for _ in range(3):
        for div in soup.find_all("div"):
            text = div.get_text(strip=True)

            # Keep div if it still contains meaningful text
            if text:
                continue

            # Keep div if it contains important structural elements
            if div.find(["table", "p", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6"]):
                continue

            div.decompose()

    return str(soup)