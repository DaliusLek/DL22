import hashlib
import io
import zipfile
from unittest.mock import Mock, patch

import pytest
import requests
import download


def make_response(status, data, content_range=None):
    response = requests.Response()
    response.status_code = status
    response.url = "https://example.invalid/test.zip"
    response.headers["Content-Length"] = str(len(data))

    if content_range is not None:
        response.headers["Content-Range"] = content_range

    response._content = data
    response._content_consumed = True
    response.iter_content = Mock(
        return_value=iter([data])
    )

    return response

# keturi testavimo scenarijai:
@pytest.mark.parametrize(
    "scenario", ["FT-01", "FT-02", "FT-03", "FT-04"]
)
def test_download_recovery(tmp_path, scenario):

    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "data.txt", "Testiniai palydoviniai duomenys"
        )

    original = buffer.getvalue()
    half = len(original) // 2

    expected_hash = hashlib.sha256(original).hexdigest() #failu kontroliniu sumu apskaiciavimas
    success = make_response(200, original)

    if scenario == "FT-01":
        responses = [
            requests.exceptions.ConnectionError("Rysio klaida"),
            success
        ]

    elif scenario == "FT-02":
        responses = [
            requests.exceptions.Timeout("Timeout"),
            success
        ]

    elif scenario == "FT-03":
        responses = [
            make_response(503, b""),
            success
        ]

    else:
        interrupted = make_response(200, original)

        def broken_stream():
            yield original[:half]
            raise requests.exceptions.ChunkedEncodingError(
                "Rysys nutruko"
            )

        interrupted.iter_content = Mock(
            side_effect=lambda **kw: broken_stream()
        )

        resumed = make_response(
            206,
            original[half:],
            f"bytes {half}-{len(original)-1}/{len(original)}"
        )

        responses = [interrupted, resumed]

    session = Mock()
    session.headers = {}
    session.get.side_effect = responses
    events = []

    print(f"\n=== {scenario} ===")

    with patch(
        "download.requests.Session", return_value=session
    ), patch(
        "download.get_download_token", return_value="test-token"
    ), patch(
        "download.time.sleep", return_value=None
    ):

        result = download.download_products(
            downloads=[{
                "id": "test",
                "url": "https://example.invalid/test.zip"
            }],
            selected_date="2026-11-15",
            token="test-token",
            dataset_dir=tmp_path,
            progress_callback=lambda message, details:
                events.append(details.get("event"))
        )

    file = tmp_path / "test.zip"

    actual_hash = (
        hashlib.sha256(file.read_bytes()).hexdigest()
        if file.exists() else None
    )

    print("HTTP uzklausu skaicius:", session.get.call_count)
    print("Etaloninis SHA-256:", expected_hash)
    print("Gautas SHA-256:    ", actual_hash)

    print(
        "Failo atitiktis:",
        "TAIP" if actual_hash == expected_hash else "NE"
    )

    #rezultatu tikrinimas
    assert result["complete"]
    assert result["successful"] == ["test"]
    assert session.get.call_count == 2
    assert "retry" in events
    assert actual_hash == expected_hash

    assert not (tmp_path / "test.zip.part").exists()

    if scenario == "FT-04":
        range_header = session.get.call_args_list[1].kwargs[
            "headers"
        ].get("Range")

        print("Pratesimo antraste:", range_header)

        #atsisiuntimo pratesimo tikrinimas
        assert range_header == f"bytes={half}-"
        assert "resume" in events