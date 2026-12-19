"""Command line: python -m soiluniverse [explore | export]"""
import sys


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "explore":
        import webbrowser

        from .export import ROOT
        webbrowser.open((ROOT / "explorer" / "index.html").as_uri())
    elif command == "export":
        from . import load
        from .export import write
        write(load())
    else:
        print("Usage: python -m soiluniverse explore   open the explorer in the browser\n"
              "       python -m soiluniverse export    rewrite universe.json, llms.txt, explorer/data.js, and the skill for Claude")
        raise SystemExit(0 if not command else 2)


if __name__ == "__main__":
    main()
