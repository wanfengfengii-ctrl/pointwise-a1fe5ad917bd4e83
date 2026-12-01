import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.browser import ROOT, process_browser

SCENE = ROOT / "examples" / "follow_lamps.json"
REHEARSAL = "dress"


def expect(actual, expected):
    if actual != expected:
        raise AssertionError(f"Expected {expected!r}, got {actual!r}")


def lamp(page, key):
    row = page.lamps[key]
    return tuple(row[name] for name in ("data-color", "data-follow-state", "data-follow-path", "data-action"))


def follow(browser, page, target, source):
    return browser.submit(page.forms[f"follow-{target}"], source=source)


def withdraw(browser, action_id):
    return browser.request("POST", "/withdraw", {"rehearsal": REHEARSAL, "action_id": action_id})


def open_fixture(browser):
    issued = browser.publish(json.loads(SCENE.read_text(encoding="utf-8")))
    expect(issued.status, 201)
    revision = int(issued.nodes["scene-output"]["data-revision"])
    page = browser.open(REHEARSAL, revision)
    expect(page.status, 200)
    trials = []
    for color in ("white", "blue", "white"):
        page = browser.submit(page.forms["set-A"], color=color)
        trials.append(page.accepted_id())
    page = browser.submit(page.forms["set-B"], color="red")
    return page, trials, page.accepted_id()


def trial(database, order, mode):
    follows = mode == "feature"
    interrupted = order == (2, 1)
    with process_browser(database) as browser:
        page, trials, red = open_fixture(browser)
        if follows:
            page = follow(browser, page, "B", "A")
            expect(page.status, 200)
            page = follow(browser, page, "C", "B")
            expect(page.status, 200)
            expect(lamp(page, "B"), ("red", "paused", "B", str(red)))
            expect(lamp(page, "C"), ("red", "active", "C B", str(red)))
            saved = page.forms["sample-follow-C"]
            rejected = follow(browser, page, "A", "C")
            expect(rejected.status, 422)
            expect(lamp(rejected, "C"), lamp(page, "C"))
            expect(rejected.action_count(), page.action_count())
        else:
            page = browser.submit(page.forms["sample-B"], target="C")
            red = page.accepted_id()
            saved = page.forms["sample-C"]

        start_count = page.action_count()
        shades = []
        for index in order:
            page = withdraw(browser, trials[index])
            expect(page.status, 200)
            shades.append(page.colors()["C"])
        expect(shades, ["blue" if follows and interrupted else "red", "red"])
        expect(page.colors(), {"A": "white", "B": "red", "C": "red"})
        expect(page.action_count(), start_count)

    with process_browser(database) as browser:
        result = browser.submit(saved, target="A")
        expected_status = 409 if follows and interrupted else 200
        expect(result.status, expected_status)
        if expected_status == 409:
            expect(result.action_count(), start_count)
            expect(result.nodes["feedback"]["data-receipt"], "")
            expect(lamp(result, "C"), ("red", "active", "C B", str(red)))
            result = browser.submit(result.forms["sample-follow-C"], target="A")
        sample_id = result.accepted_id()
        expect(result.action_count(), start_count + 1)
        receipt = browser.receipt(REHEARSAL, sample_id).nodes["receipt"]
        expect(receipt["data-kind"], "sample")
        expect(receipt["data-source"], str(red))
        if follows:
            expect(receipt["data-follow-path"], "C B")
            expect(lamp(result, "C"), ("red", "active", "C B A", str(sample_id)))
            if interrupted:
                result = follow(browser, result, "C", "")
                expect(result.status, 200)
                expect(lamp(result, "C"), ("white", "ordinary", "C", ""))
                result = withdraw(browser, red)
                expect(result.status, 200)
        recap = browser.submit(result.forms["close"])
        expect(recap.status, 200)
        if follows:
            expect(lamp(recap, "C"), lamp(result, "C"))

    with process_browser(database) as browser:
        reopened = browser.recap(REHEARSAL)
        expect(reopened.status, 200)
        expect(reopened.colors(), recap.colors())
        if follows:
            for key in recap.lamps:
                expect(lamp(reopened, key), lamp(recap, key))
            receipt = browser.receipt(REHEARSAL, sample_id).nodes["receipt"]
            expect(receipt["data-source"], str(red))
            expect(receipt["data-follow-path"], "C B")
            expect(receipt["data-state"], "withdrawn" if interrupted else "effective")
        print(json.dumps({"mode": mode, "withdrawals": [trials[i] for i in order], "C": shades,
                          "saved_form_status": expected_status, "receipt": sample_id,
                          "reopened_colors": reopened.colors()}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="在独立排练库办理两种撤销顺序")
    parser.add_argument("mode", choices=("baseline", "feature"))
    mode = parser.parse_args().mode
    with TemporaryDirectory() as folder:
        for order in ((1, 2), (2, 1)):
            database = Path(folder) / f"order-{order[0]}-{order[1]}.sqlite3"
            trial(database, order, mode)


if __name__ == "__main__":
    main()
