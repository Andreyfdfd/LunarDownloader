from youtube_provider import classify, SearchError

valid = "dQw4w9WgXcQ"

assert len(valid) == 11

for url in (
    "https://youtu.be/" + valid,
    "https://www.youtube.com/watch?v=" + valid,
    "https://youtube.com/shorts/" + valid,
    "https://youtube.com/live/" + valid,
    "https://music.youtube.com/watch?v=" + valid
):
    kind, canonical = classify(url)

    assert kind == "url"
    assert canonical == (
        "https://www.youtube.com/watch?v=" + valid
    )

for invalid in (
    "",
    valid[:-1],
    valid + "A",
    valid[:-1] + "!",
    "../" + valid,
    valid + "/extra"
):
    try:
        classify("https://youtu.be/" + invalid)
    except SearchError:
        continue

    raise AssertionError(
        "Invalid identifier accepted: " + repr(invalid)
    )

print("[PASS] Five supported URL forms")
print("[PASS] Invalid identifier lengths and characters rejected")
print("[PASS] URL BOUNDARY TESTS")