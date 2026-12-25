import csv
import io
import itertools
import json
import random
import shutil
import subprocess
import unittest

from omarchy_bridge_tools.app import HTML, _normalize_data
from omarchy_bridge_tools.scoring import butler_datum, duplicate_score, evaluate_hand, imps, rubber_score


NODE = shutil.which("node")
SCRIPT = HTML.split("<script>")[1].split("</script>")[0]
DOM = """
const input = JSON.parse(require("node:fs").readFileSync(0, "utf-8"));
const elements = new Map();
const element = () => ({
  value: "", text: "", children: [], events: {}, dataset: {},
  get textContent() { return this.text; },
  set textContent(value) { this.text = value; this.children.length = 0; },
  classList: { add() {}, remove() {}, toggle() {} },
  addEventListener(name, handler) { this.events[name] = handler; },
  append(...children) { this.children.push(...children); },
  appendChild(child) { this.append(child); },
  replaceChildren(...children) { this.children = children; }
});
globalThis.document = {
  querySelectorAll() { return []; },
  createElement: element,
  getElementById(id) {
    if (!elements.has(id)) elements.set(id, element());
    return elements.get(id);
  }
};
globalThis.Option = function(label, value) { this.label = label; this.value = value; };
globalThis.setTimeout = () => 0;
const saved = (revision) => ({ ok: true, json: async () => ({ status: "ok", revision }) });
"""


@unittest.skipUnless(NODE, "Node is optional for embedded JavaScript checks")
class TestBrowserLogic(unittest.TestCase):
    def browser(self, code, data=None):
        driver = "(async () => {\n" + code + "\n})().catch((error) => { console.error(error); process.exitCode = 1; });"
        before, after = SCRIPT.rsplit("  init();", 1)
        process = subprocess.run(
            [NODE, "-e", DOM + before + driver + after],
            input=json.dumps(data),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        return json.loads(process.stdout)

    def test_duplicate_rubber_imp_and_butler_parity(self):
        contracts = list(itertools.product(range(1, 8), ["C", "D", "H", "S", "NT"], range(3), [False, True], range(14)))
        rubber_cases = [
            (*contract, honours, defenders)
            for contract in contracts
            for honours in ([0, 150] if contract[1] == "NT" else [0, 100, 150])
            for defenders in ([False] if not honours else [False, True])
        ]
        boards = [[], [10], [10, 40], [-10, -40], [-30, 20], [420, 420, 450, 170, -50], [-90, 10, 10, 30, 50, 90]]
        diffs = list(range(-4100, 4101))
        duplicate, rubber, butler, imp_results = self.browser("""
console.log(JSON.stringify([
  input.contracts.map((args) => scoreBreakdown(...args).total),
  input.rubber.map((args) => rubberDealScore(...args)),
  input.boards.map(butlerDatum),
  input.diffs.map(calcImps)
]));
""", {"contracts": [*contracts, (0, "NT", 0, False, 0)], "rubber": rubber_cases, "boards": boards, "diffs": diffs})
        self.assertEqual(duplicate, [duplicate_score(*args) for args in contracts] + [0])
        self.assertEqual(rubber, [
            rubber_score(*args, honours=honours, honours_side="defenders" if defenders else "declarer")
            for *args, honours, defenders in rubber_cases
        ])
        self.assertEqual(butler, [butler_datum(scores) for scores in boards])
        self.assertEqual(imp_results, [imps(diff) for diff in diffs])

    def test_hand_evaluator_parity_and_invalid_input(self):
        rng = random.Random(26)
        deck = list(itertools.product(range(4), "AKQJT98765432"))
        hands = [
            ("AKQ4", "AK2", "K85", clubs, system)
            for clubs in ["973", "J73", "Q73", "K73", "A73"]
            for system in ["Acol", "SAYC"]
        ]
        for _ in range(100):
            suits = ["", "", "", ""]
            for suit, rank in rng.sample(deck, 13):
                suits[suit] += rank
            hands.extend([(*suits, "Acol"), (*suits, "SAYC")])
        invalid = [
            ("AKQ?", "AK2", "K85", "973"), ("AAQ4", "AK2", "K85", "973"),
            ("AKQ4", "AK2", "T108", "973"), ("AKQ4", "AK2", "K85", ""),
            ("AKQ45", "AK2", "K85", "973"), ("", "", "", ""),
        ]
        successful, errors = self.browser("""
console.log(JSON.stringify([
  input.hands.map((hand) => evaluateHand(...hand)),
  input.invalid.map((hand) => {
    try { evaluateHand(...hand); return null; } catch (error) { return error.message; }
  })
]));
""", {"hands": hands, "invalid": invalid})
        self.assertEqual(successful, [evaluate_hand(*hand) for hand in hands])
        for hand, actual in zip(invalid, errors):
            with self.subTest(hand=hand), self.assertRaises(ValueError) as expected:
                evaluate_hand(*hand)
            self.assertTrue(actual.startswith(str(expected.exception).split(":")[0].rstrip(".")))

    def test_csv_neutralizes_text_and_uses_crlf_without_changing_scores(self):
        output, empty = self.browser("""
console.log(JSON.stringify([travellerCsv(input), travellerCsv([])]));
""", [
            {"board": 1, "nsPair": "=pair", "ewPair": "+pair", "lead": "-lead", "notes": "@notes", "ns": -420},
            {"board": 2, "nsPair": "\tpair", "ewPair": "\rpair", "lead": '♠,"K"', "notes": 'a "note"', "ns": 0},
            {"board": 3, "nsPair": "East", "ewPair": "West", "lead": " ♠K", "notes": "normal", "ns": 620},
        ])
        self.assertEqual(output.count("\r\n"), 4)
        self.assertNotIn("\n", output.replace("\r\n", ""))
        self.assertTrue(output.endswith("\r\n"))
        rows = list(csv.DictReader(io.StringIO(output, newline="")))
        fields = ("nsPair", "ewPair", "lead", "notes", "nsScore", "ewScore")
        self.assertEqual([tuple(row[k] for k in fields) for row in rows], [
            ("'=pair", "'+pair", "'-lead", "'@notes", "-420", "420"),
            ("'\tpair", "'\rpair", '♠,"K"', 'a "note"', "0", "0"),
            ("East", "West", " ♠K", "normal", "620", "-620"),
        ])
        self.assertEqual(empty, output.split("\r\n")[0] + "\r\n")

    def test_invalid_import_does_not_save_and_valid_backup_is_normalized(self):
        untouched, errors, current, requests = self.browser("""
state = { boards: [{ board: 2 }], rubber: newRubber(), convention: { partnership: "We" }, extra: true };
const previous = JSON.stringify(state);
const requests = [];
globalThis.fetch = async (_, request) => { requests.push(JSON.parse(request.body)); return saved(requests.length); };
const fileInput = $("imp-file");
const errors = [];
const untouched = [];
for (const raw of input) {
  fileInput.files = [{ text: async () => raw }];
  await fileInput.events.change({ target: fileInput });
  errors.push($("toast").textContent);
  untouched.push(JSON.stringify(state) === previous && requests.length === 0 && fileInput.value === "");
}
fileInput.files = [{ text: async () => JSON.stringify({
  traveller: { "3": [{ ns: 100 }] }, rubber: { history: [] },
  conventions: { notes: "Imported" }, future: "kept", revision: 100, expectedRevision: 100, baseRevision: 100
}) }];
await fileInput.events.change({ target: fileInput });
console.log(JSON.stringify([untouched, errors, state, requests]));
""", ['[{}]', '{}', '{"boards":[null]}', '{"rubber":{"history":[null]}}', '{"convention":{"notes":123}}'])
        self.assertTrue(all(untouched))
        self.assertTrue(all(message.startswith("Import failed: ") for message in errors))
        self.assertEqual(current["boards"], [{"board": 3, "ns": 100}])
        self.assertEqual(current["convention"], {"partnership": "We", "notes": "Imported"})
        self.assertEqual(current["rubber"]["weGames"], 0)
        self.assertTrue(current["extra"])
        self.assertEqual(current["future"], "kept")
        self.assertEqual(requests, [{**current, "expectedRevision": 0}])

    def test_grouped_traveller_import_does_not_keep_deleted_results_in_backups(self):
        snapshots, exports, canonicalized = self.browser("""
const snapshots = [];
const exports = [];
globalThis.fetch = async (_, request) => { snapshots.push(JSON.parse(request.body)); return saved(snapshots.length); };
globalThis.URL.createObjectURL = (blob) => { exports.push(blob); return "blob:demo"; };
const oldElement = document.createElement;
document.createElement = (tag) => ({ ...oldElement(tag), click() {} });
state = prepareImport(state, JSON.stringify({ traveller: { "1": [{ ns: 140 }, { ns: 100 }] } }));
const canonicalized = !Object.hasOwn(state, "traveller");
state.traveller = { "1": [...state.boards] };
renderTraveller();
const table = $("boards-box").children.find((node) => node.children.length === 3);
const firstRow = table.children[1];
await firstRow.children.at(-1).children[0].events.click();
$("exp-json-btn").events.click();
state.traveller = { "1": [...state.boards] };
await $("clear-trav-btn").events.click();
await $("clear-trav-btn").events.click();
$("exp-json-btn").events.click();
console.log(JSON.stringify([snapshots, await Promise.all(exports.map(async (blob) => JSON.parse(await blob.text()))), canonicalized]));
""")
        self.assertTrue(canonicalized)
        for versions in (snapshots, exports):
            self.assertEqual([data["boards"] for data in versions], [[{"board": 1, "ns": 100}], []])
            self.assertTrue(all("traveller" not in data for data in versions))

    def test_convention_import_keeps_traveller_loaded_from_session_file(self):
        grouped = {"3": [{"board": 1, "ns": 140, "extra": True}], "5": [], "7": [{"ns": -50}]}
        for data, expected in (
            ({"traveller": grouped}, [{"board": 3, "ns": 140, "extra": True}, {"board": 7, "ns": -50}]),
            ({"boards": [{"board": 8, "ns": 420}], "traveller": grouped}, [{"board": 8, "ns": 420}]),
            ({"traveller": {"5": []}}, []),
        ):
            with self.subTest(data=data):
                loaded, requests = self.browser("""
const requests = [];
globalThis.fetch = async (_, request) => {
  if (request) requests.push(JSON.parse(request.body));
  return request ? saved(input.revision + 1) : { ok: true, json: async () => ({ data: input }) };
};
await init();
const loaded = state.boards;
const fileInput = $("imp-file");
fileInput.files = [{ text: async () => JSON.stringify({ convention: { partnership: "Imported" } }) }];
await fileInput.events.change({ target: fileInput });
console.log(JSON.stringify([loaded, requests]));
""", _normalize_data(data))
                self.assertEqual(loaded, expected)
                self.assertEqual(len(requests), 1)
                self.assertEqual(requests[0]["boards"], expected)
                self.assertNotIn("traveller", requests[0])
                self.assertEqual(requests[0]["convention"]["partnership"], "Imported")

    def test_save_queue_uses_ordered_snapshots_and_recovers_after_error(self):
        result = self.browser("""
state = { boards: [] };
const calls = [];
dataRevision = 5;
globalThis.fetch = (_, request) => new Promise((resolve) => calls.push({ resolve, body: JSON.parse(request.body) }));
const first = saveData();
state.boards.push({ board: 1 });
const second = saveData("Second saved");
state.boards.push({ board: 2 });
const third = saveData("Third saved");
await Promise.resolve();
const before = calls.length;
calls[0].resolve({ ok: false, json: async () => ({ error: "Disk unavailable" }) });
await first;
const error = [$("save-error").hidden, $("save-error").textContent];
await Promise.resolve();
calls[1].resolve(saved(6));
await second;
const secondResult = [$("save-error").hidden, $("toast").textContent];
await Promise.resolve();
calls[2].resolve(saved(7));
await third;
console.log(JSON.stringify([before, calls.map((call) => call.body.boards), error, ...secondResult,
  calls.map((call) => call.body.expectedRevision), dataRevision, $("save-conflict").hidden]));
""")
        self.assertEqual(result, [1, [[], [{"board": 1}], [{"board": 1}, {"board": 2}]],
                                  [False, "Could not save locally; changes are not saved: Disk unavailable"],
                                  True, "Second saved", [5, 5, 6], 7, True])

    def test_conflict_preserves_and_exports_draft_then_reloads_latest(self):
        result = self.browser("""
const calls = [];
let loadCount = 0;
globalThis.fetch = async (_, request) => {
  if (request) {
    calls.push(JSON.parse(request.body));
    if (calls.length === 1) {
      return { status: 409, json: async () => ({ currentRevision: 1, message: "Newer session" }) };
    }
    return saved(2);
  }
  loadCount++;
  if (loadCount === 2) throw new Error("Offline");
  const latest = loadCount === 3;
  return { ok: true, json: async () => ({
    data: { revision: latest ? 1 : 0, boards: latest ? [{ board: 7 }] : [],
      convention: { partnership: latest ? "Latest" : "Initial" } }
  }) };
};
const exports = [];
URL.createObjectURL = (blob) => { exports.push(blob); return "blob:demo"; };
const oldElement = document.createElement;
let filename;
document.createElement = (tag) => ({ ...oldElement(tag), click() { filename = this.download; } });
await init();
const hiddenOnLoad = $("save-conflict").hidden;
state.boards.push({ board: 2 });
const stale = saveData();
state.boards.push({ board: 3 });
await saveData();
await stale;
const warning = [$("save-conflict").hidden, $("save-conflict-message").textContent, dataRevision];
$("export-draft-btn").events.click();
const draft = JSON.parse(await exports[0].text());
await $("reload-latest-btn").events.click();
const failedReload = [$("save-conflict").hidden, $("save-error").textContent, state.boards];
await $("reload-latest-btn").events.click();
const loaded = [state.boards, $("conv-grid").children[0].children[0].value,
  $("save-conflict").hidden, $("save-error").hidden, dataRevision];
await saveData();
console.log(JSON.stringify({ hiddenOnLoad, warning, filename, draft, failedReload, loaded, calls, loadCount }));
""")
        self.assertTrue(result["hiddenOnLoad"])
        self.assertFalse(result["warning"][0])
        self.assertIn("Newer session", result["warning"][1])
        self.assertEqual(result["warning"][2], 0)
        self.assertEqual(result["filename"], "bridge-tools-draft.json")
        self.assertEqual(result["draft"]["boards"], [{"board": 2}, {"board": 3}])
        self.assertFalse(result["failedReload"][0])
        self.assertIn("Offline", result["failedReload"][1])
        self.assertEqual(result["failedReload"][2], result["draft"]["boards"])
        self.assertEqual(result["loaded"], [[{"board": 7}], "Latest", True, True, 1])
        self.assertEqual([call["expectedRevision"] for call in result["calls"]], [0, 1])
        self.assertEqual(result["loadCount"], 3)

    def test_reload_latest_keeps_edits_made_while_request_is_pending(self):
        result = self.browser("""
const calls = [];
let finishReload;
globalThis.fetch = (_, request) => {
  if (!request) return new Promise((resolve) => { finishReload = resolve; });
  calls.push(JSON.parse(request.body));
  return calls.length === 1
    ? { status: 409, json: async () => ({ currentRevision: 1, message: "Newer session" }) }
    : saved(2);
};
$("s-board").value = "2";
$("s-tricks").value = "10";
await $("add-trav-btn").events.click();
const reloading = $("reload-latest-btn").events.click();
await Promise.resolve();
$("s-board").value = "3";
await $("add-trav-btn").events.click();
finishReload({ ok: true, json: async () => ({ data: { revision: 1, boards: [{ board: 7 }] } }) });
await reloading;
const draft = state.boards.map(({ board }) => board);
const warning = [$("save-conflict").hidden, $("save-error").textContent, dataRevision];
await $("overwrite-btn").events.click();
console.log(JSON.stringify({ draft, warning, calls, savedRevision: dataRevision }));
""")
        self.assertEqual(result["draft"], [2, 3])
        self.assertFalse(result["warning"][0])
        self.assertIn("Reload canceled", result["warning"][1])
        self.assertEqual(result["warning"][2], 0)
        self.assertEqual([call["expectedRevision"] for call in result["calls"]], [0, 1])
        self.assertEqual([[row["board"] for row in call["boards"]] for call in result["calls"]], [[2], [2, 3]])
        self.assertEqual(result["savedRevision"], 2)

    def test_overwrite_remains_conditional_and_uses_current_draft(self):
        calls, raced, succeeded, revision = self.browser("""
const calls = [];
dataRevision = 7;
globalThis.fetch = async (_, request) => {
  calls.push(JSON.parse(request.body));
  if (calls.length < 3) {
    return { status: 409, json: async () => ({ currentRevision: 7 + calls.length, message: "Newer session" }) };
  }
  return saved(calls.length + 7);
};
state.boards = [{ board: 1 }];
await saveData();
state.boards.push({ board: 2 });
await $("overwrite-btn").events.click();
const raced = [$("save-conflict").hidden, dataRevision];
await saveData();
await $("overwrite-btn").events.click();
const succeeded = [$("save-conflict").hidden, dataRevision];
await saveData();
console.log(JSON.stringify([calls, raced, succeeded, dataRevision]));
""")
        self.assertEqual([call["expectedRevision"] for call in calls], [7, 8, 9, 10])
        self.assertEqual([call["boards"] for call in calls],
                         [[{"board": 1}]] + [[{"board": 1}, {"board": 2}]] * 3)
        self.assertEqual(raced, [False, 7])
        self.assertEqual(succeeded, [True, 10])
        self.assertEqual(revision, 11)

    def test_rubber_honours_options_and_game_breaks(self):
        suit, notrump, lines, empty = self.browser("""
$("r-suit").value = "H";
syncRubberHonoursOptions();
const suit = $("r-hon").children;
$("r-suit").value = "NT";
syncRubberHonoursOptions();
console.log(JSON.stringify([suit, $("r-hon").children, rubberBelowLines(input), rubberBelowLines([])]));
""", [
            {"weBelow": 60, "note": "First partscore"},
            {"theyBelow": 40, "note": "Their partscore"},
            {"weBelow": 60, "note": "Game"},
            {"theyBelow": 60, "note": "Next partscore"},
        ])
        self.assertEqual([item["value"] for item in suit], ["0", "100", "150"])
        self.assertEqual([(item["value"], item["label"]) for item in notrump], [("0", "None (0)"), ("150", "4 aces in one hand (150)")])
        self.assertEqual(lines["we"][-1], {"text": "Game 1 · We", "cls": "rubber-game"})
        self.assertEqual(lines["they"], [
            {"text": "+40 (Their partscore)"}, lines["we"][-1], {"text": "+60 (Next partscore)"},
        ])
        self.assertEqual(empty, {"we": [], "they": []})

    def test_rubber_contract_edits_preserve_explicit_honours_until_next_deal(self):
        result = self.browser("""
globalThis.fetch = async () => saved(1);
for (const [id, value] of Object.entries({side: "we", suit: "S", level: "2", tricks: "8", dbl: "0"})) {
  $("r-" + id).value = value;
}
syncRubberHonoursOptions();
$("r-hon").value = "100";
$("r-hon-side").value = "we";
$("r-side").value = "they";
$("r-side").events.change?.();
$("r-suit").value = "H";
$("r-suit").events.change();
const retained = [$("r-hon").value, $("r-hon-side").value];
await $("r-add-btn").events.click();
const reset = [$("r-hon").value, $("r-hon-side").value];
$("r-hon").value = "150";
$("r-suit").value = "NT";
$("r-suit").events.change();
const afterNT = $("r-hon").value;
$("r-hon").value = "150";
await $("r-add-btn").events.click();
console.log(JSON.stringify([retained, reset, afterNT, state.rubber.history.map((h) => [h.weAbove, h.theyAbove])]));
""")
        self.assertEqual(result, [["100", "we"], ["0", ""], "0", [[100, 0], [0, 150]]])

    def test_traveller_allows_multiple_tables_without_pair_ids(self):
        boards, writes, message, blanks = self.browser("""
state.boards = [{ board: 1, nsPair: "NS", ewPair: "EW", ns: 140 }];
const requests = [];
globalThis.fetch = async (_, request) => { requests.push(JSON.parse(request.body)); return saved(requests.length); };
$("s-board").value = "1";
$("s-tricks").value = "10";
const add = $("add-trav-btn").events.click;
$("s-ew").value = "4";
await add();
$("s-ns").value = " ";
$("s-ew").value = "5";
await add();
$("s-ns").value = "4";
$("s-ew").value = "";
await add();
const blanks = repeatedPairs([{ nsPair: "", ewPair: " " }, { nsPair: "", ewPair: "" }]);
console.log(JSON.stringify([state.boards.map((b) => [b.nsPair, b.ewPair]), requests.length, $("toast").textContent, blanks]));
""")
        self.assertEqual(boards, [["NS", "EW"], ["", "4"], ["", "5"]])
        self.assertEqual(writes, 2)
        self.assertIn("Each pair can appear only once", message)
        self.assertEqual(blanks, [])

    def test_literal_direction_pair_ids_rank_and_block_duplicates(self):
        pairs, displayed, ranked, requests, errors = self.browser("""
const requests = [];
globalThis.fetch = async (_, request) => { requests.push(JSON.parse(request.body)); return saved(requests.length); };
const add = $("add-trav-btn").events.click;
$("s-board").value = "1";
$("s-tricks").value = "10";
await add();
await add();
$("s-ns").value = " NS ";
$("s-ew").value = "EW";
await add();
const table = $("boards-box").children.at(-1);
const displayed = table.children.slice(1).map((row) => row.children.slice(0, 2).map((cell) => cell.textContent));
const ranked = $("standings-box").children.at(-1).children.slice(1).map((row) => row.children[1].textContent);
const errors = [];
for (const [ns, ew] of [["3", "NS"], ["EW", "4"]]) {
  $("s-ns").value = ns;
  $("s-ew").value = ew;
  await add();
  errors.push($("toast").textContent);
}
console.log(JSON.stringify([state.boards.map((row) => [row.nsPair, row.ewPair]), displayed, ranked, requests.length, errors]));
""")
        self.assertEqual(pairs, [["", ""], ["", ""], ["NS", "EW"]])
        self.assertEqual(displayed, [["NS", "EW"], ["NS", "EW"], ["NS", "EW"]])
        self.assertCountEqual(ranked, ["NS", "EW"])
        self.assertEqual(requests, 3)
        self.assertEqual(len(errors), 2)
        self.assertTrue(all("Each pair can appear only once" in message for message in errors))

    def test_pair_duplicates_and_preset_preserves_printable_partnership(self):
        pairs, original, card, print_field = self.browser(r"""
state.convention = { partnership: "Ward & Partner" };
PRESETS = { System: { partnership: "Template", system: "Example" } };
$("preset-select").value = "System";
globalThis.fetch = async () => saved(1);
await $("apply-preset-btn").events.click();
const [input, print] = $("conv-grid").children[0].children;
const original = input.value;
input.value = "Line one\n" + "A long line ".repeat(40);
input.events.input();
console.log(JSON.stringify([repeatedPairs([{ nsPair: "1", ewPair: "2" }, { nsPair: " 2 ", ewPair: "3" }]),
  original, state.convention, print.textContent]));
""")
        self.assertEqual(pairs, ["2"])
        self.assertEqual(original, "Ward & Partner")
        self.assertEqual(card["system"], "Example")
        self.assertEqual(card["partnership"], "Line one\n" + "A long line " * 40)
        self.assertEqual(print_field, card["partnership"])
