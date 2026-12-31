#!/usr/bin/env python3
"""Checks ps3_pictures.py on made-up pictures: python3 test_ps3_pictures.py. No game data needed."""
import contextlib
import io
import os
import sys
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ps3_pictures


def dump(root, size=(1920, 1080), mode="RGB"):
    """A PS3 folder whose picture is a different colour at every place."""
    folder = os.path.join(root, "PS3 game", "PS3_GAME")
    os.makedirs(folder)
    open(os.path.join(folder, "PARAM.SFO"), "wb").close()
    across, down = Image.linear_gradient("L").rotate(90).resize(size), Image.linear_gradient("L").resize(size)
    picture = Image.merge("RGB", (across, down, Image.new("L", size, 90)))
    if mode == "RGBA":
        picture.putalpha(Image.new("L", size, 0))
    picture.save(os.path.join(folder, "PIC1.PNG"))
    return os.path.dirname(folder), picture


def run(*args):
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        assert ps3_pictures.main(list(args)) == 0
    return said.getvalue()


def refused(*args):
    try:
        ps3_pictures.main(list(args))
    except SystemExit as e:
        assert isinstance(e.code, str), e.code
        return e.code
    raise AssertionError(f"accepted: {args}")


def opened(out, name):
    with Image.open(os.path.join(out, name)) as picture:
        assert picture.format == "PNG" and picture.mode == "RGB", (name, picture.format, picture.mode)
        return picture.copy()


def the_picture_is_the_ps3s(tmp):
    ps3, picture = dump(tmp)
    out = os.path.join(tmp, "out")
    assert "publish" in run("--ps3", ps3, "--out", out)
    assert sorted(os.listdir(out)) == ["pic0.png", "pic1.png"]
    for name in ("pic0.png", "pic1.png"):
        assert opened(out, name).tobytes() == picture.tobytes(), name


def an_icon_is_a_square_of_it(tmp):
    ps3, picture = dump(tmp)
    out = os.path.join(tmp, "out")
    run("--ps3", ps3, "--out", out, "--icon", "700,20,1024")
    assert opened(out, "icon0.png").tobytes() == picture.crop((700, 20, 1724, 1044)).resize((512, 512), Image.LANCZOS).tobytes()
    run("--ps3", ps3, "--out", out, "--icon", "1408,568,512")  # the corner, as it is
    assert opened(out, "icon0.png").tobytes() == picture.crop((1408, 568, 1920, 1080)).tobytes()
    run("--ps3", ps3, "--out", out)
    assert not os.path.exists(os.path.join(out, "icon0.png")), "an icon nobody asked for this time"


def a_square_that_doesnt_fit_is_refused(tmp):
    ps3, _ = dump(tmp)
    out = os.path.join(tmp, "out")
    for square in ("1409,0,512", "0,569,512", "-1,0,512", "0,0,1081"):
        assert "1920x1080" in refused("--ps3", ps3, "--out", out, f"--icon={square}"), square
    assert "512" in refused("--ps3", ps3, "--out", out, "--icon", "0,0,511")  # smaller would only be enlarged
    for square in ("5,5", "a,b,c", "0,0,512,1"):
        assert "LEFT,TOP,SIZE" in refused("--ps3", ps3, "--out", out, "--icon", square), square
    assert not os.path.exists(out)


def other_kinds_fit_the_ps4_too(tmp):
    ps3, _ = dump(tmp, size=(1280, 720), mode="RGBA")
    out = os.path.join(tmp, "out")
    run("--ps3", ps3, "--out", out)
    picture = opened(out, "pic1.png")
    assert picture.size == (1920, 1080)
    assert picture.getextrema() == ((0, 0), (0, 0), (0, 0)), "what is transparent on the PS3 is black"


def a_folder_without_it_is_refused(tmp):
    os.makedirs(os.path.join(tmp, "PS3_GAME"))
    assert "PIC1.PNG" in refused("--ps3", tmp, "--out", os.path.join(tmp, "out"))
    assert "PIC1.PNG" in refused("--ps3", os.path.join(tmp, "none"), "--out", os.path.join(tmp, "out"))


def main():
    failed = 0
    for test in (the_picture_is_the_ps3s, an_icon_is_a_square_of_it, a_square_that_doesnt_fit_is_refused,
                 other_kinds_fit_the_ps4_too, a_folder_without_it_is_refused):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                test(tmp)
                print("ok   ", test.__name__.replace("_", " "))
            except Exception as e:  # noqa: BLE001
                failed += 1
                print("FAIL ", test.__name__.replace("_", " "), "\n   ", type(e).__name__, str(e)[:500])
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
