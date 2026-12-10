from urllib.parse import parse_qs, urlparse

from files import CvFiles, make_s3_client


def test_download_links_use_the_regional_endpoint(monkeypatch):
    # Links signed for the global endpoint (bucket.s3.amazonaws.com) are rejected by
    # S3 for new buckets outside us-east-1.
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    url = CvFiles(make_s3_client("eu-central-1"), "my-bucket").download_link("cv/u/a/x.pdf", "cv.pdf")
    parsed = urlparse(url)
    assert parsed.netloc == "my-bucket.s3.eu-central-1.amazonaws.com"
    query = parse_qs(parsed.query)
    assert query["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert query["X-Amz-Expires"] == ["60"]
