"""Show what to inspect before one useful edit. Offline. No learning or writes by default."""
import argparse
import json
from pathlib import Path
import runpy
import sys


HERE = Path(__file__).resolve().parent
SKILL = HERE.parent


def load(name):
    # Run with python3 -I -B -S to ignore the working directory and site hooks.
    return runpy.run_path(str(HERE / (name + ".py")))


def demo():
    return [
        [("user", "Make the train board quieter."), ("assistant", "I removed two departures."),
         ("user", "Keep every departure. Quiet the badges instead."),
         ("assistant", "I restored the rows. Only delayed trains get a colored badge."),
         ("user", "Yes. Now the delay catches my eye and I can plan the whole trip.")],
        [("user", "Quiet the event list."), ("assistant", "I shortened the list."),
         ("user", "Still too busy. Quiet the badges and restore the list.")],
        [("user", "Make the alert quiet."), ("assistant", "I suppressed every alert."),
         ("user", "Keep the first failure. Only silence retries.")],
    ]


def selected(files):
    size = 0
    for path in files:
        size += path.stat(follow_symlinks=False).st_size
        if size > 32 * 1024 * 1024:
            raise ValueError("Select at most 32 MiB in total")
    return load("exports")["read_many"](files)


def evidence(project, report):
    nodes, links = [], []

    def add(uid, label, kind, parent=None, relation=None):
        nodes.append(dict(id=uid, label=label, file_type="concept", kind=kind, source_file="local-review"))
        if parent:
            links.append(dict(source=parent, target=uid, relation=relation, confidence="INFERRED",
                              source_file="local-review"))

    add("task", project["target"] or "Current task", "task")
    for i, item in enumerate(project["neighbors"]):
        add(f"near-{i}", item["path"], "file", "task", item["reason"].replace(" ", "_"))
    if report is not None:
        add("history", f"{report['exchanges']} follow-ups to inspect", "review", "task", "check_if_relevant")
        for row in report["topics"]:
            key = row["topic"]
            add(key, f"{key.capitalize()} · {row['follow_ups']} follow-ups", "topic", "history", "mentions")
            nodes[-1]["description"] = (
                f"Also in {row['also_in_request']} earlier requests and {row['also_in_reply']} replies. "
                "Wording alone cannot distinguish a correction from a new task.")
    add("check", "Change one detail. Check what should stay the same.", "check", "task", "verify")
    return dict(directed=True, multigraph=False, graph={}, nodes=nodes, links=links)


def text(project, report):
    if project["target"]:
        print("Inspect", project["target"])
        for item in project["neighbors"]:
            print("  ", item["path"], "·", item["reason"])
        print("Graph index", project["graph"], "· Verify the source before relying on a nearby file.")
    if report is not None:
        print(report["user_turns"], "user turns in", report["conversations"], "retained conversations.")
        print(report["gaps"], "gaps ·", sum(report["excluded"].values()), "filtered or duplicate conversations.")
        print(report["exchanges"], "possible follow-ups. Repetition alone cannot establish a preference.")
        for topic in report["topics"][:5]:
            print("  ", topic["topic"], "·", topic["follow_ups"], "follow-ups,",
                  topic["also_in_request"], "also in request,", topic["also_in_reply"], "also in reply")
        if report["exchanges"]:
            print("With permission to view excerpts, try --show 1.")
        elif report["conversations"]:
            print("No matching correction. With permission to view excerpts, try --openings.")
        else:
            print("No retained conversation.")
    if not (project["target"] or report is not None):
        print("Kept · ready")
        print("Try --demo, --target FILE, --prompt or memory --help.")
    print("Protect one detail. Make the change. Check the next use. No profile changed.")


def main():
    if sys.argv[1:2] == ["memory"]:
        if sys.platform not in ("linux", "darwin"):
            sys.exit("Optional local memory requires macOS or Linux. Use the written skill here.")
        command = sys.argv.pop(1)
        load(command)["main"]()
        return
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                epilog="memory --help lists local operations.")
    p.add_argument("--target", metavar="FILE", help="project-relative file for nearby tests and uses")
    p.add_argument("--demo", action="store_true", help="try three fictional edits")
    p.add_argument("--history", action="append", type=Path, metavar="FILE", default=[],
                   help="one selected JSON or JSONL export per flag, max 16 files and 32 MiB total")
    p.add_argument("--mine", action="store_true", help="I selected my own non-sensitive, private conversations")
    p.add_argument("--phrases", action="store_true", help="reveal possible recurring wording from follow-ups")
    view = p.add_mutually_exclusive_group()
    view.add_argument("--openings", type=int, metavar="START", nargs="?", const=1,
                      help="show up to 30 clipped first user lines, starting at START (default 1)")
    view.add_argument("--episode", type=int, metavar="N", help="reveal up to five adjacent turns for opening N")
    p.add_argument("--latest", action="store_true", help="inspect the end of a numbered episode instead")
    view.add_argument("--show", type=int, metavar="N", help="reveal a numbered local exchange in clipped form")
    fmt = p.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help="structured report")
    fmt.add_argument("--graph", action="store_true", help="Graphify JSON, with paths and counts only")
    fmt.add_argument("--prompt", action="store_true", help="print just the short portable instruction")
    args = p.parse_args()
    if args.prompt or len(sys.argv) == 1:
        if len(sys.argv) > 2:
            p.error("Use --prompt alone")
        source = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        paragraphs = source.split("\n\n")
        prompt = next((part for part in paragraphs if not part.startswith(("#", "---")) and part.strip()), None)
        if prompt is None:
            p.error("Missing chat prompt in SKILL.md")
        print(prompt.strip())
        return
    if sys.platform not in ("linux", "darwin"):
        p.error("Use the written skill on this platform. Local helpers require macOS or Linux.")
    if args.demo and args.target:
        p.error("Use --demo separately from a project")
    if bool(args.history) != args.mine or len(args.history) > 16 or (args.demo and args.history):
        p.error("Choose --demo or --history FILE --mine with up to 16 selected files")
    browse = args.openings is not None or args.episode is not None
    if args.latest and args.episode is None:
        p.error("Use --latest with --episode N")
    if browse and args.phrases:
        p.error("Review phrases separately from openings and episodes")
    reveal = browse or args.show is not None or args.phrases
    if reveal and (args.graph or not (args.demo or args.history)):
        p.error("Review excerpts separately from a graph, with --demo or selected files")
    try:
        project = load("nearby")["nearby"](Path.cwd(), args.target)
        report = None
        if args.demo or args.history:
            history = load("history")
            chats = demo() if args.demo else selected(args.history)
            if browse:
                report = history["browse"](chats, openings=args.openings, episode=args.episode, latest=args.latest)
            else:
                report = history["review"](chats, phrases=args.phrases, show=args.show)
    except (OSError, ValueError, UnicodeError):
        p.error("Cannot review this input. Check the relative target, file format, size, links and exchange number.")
    if args.demo and not (args.json or args.graph or reveal):
        print("Fictional conversation")
        print("“Make the train board quieter.” I removed two departures.")
        print("“Keep every departure. Quiet the badges instead.”")
        print("I restored the rows. Only delayed trains get a colored badge.")
        print("“Yes. Now the delay catches my eye and I can plan the whole trip.”")
        print("On an alert service the same word might mean suppressing repeat notifications.")
        print("The host interprets the conversation. This is an illustration. No profile changed.")
    elif args.graph:
        print(json.dumps(evidence(project, report), indent=2))
    elif args.json or reveal:
        print(json.dumps(dict(project=project, review=report, profile_changed=False), indent=2))
    else:
        text(project, report)


if __name__ == "__main__":
    main()
