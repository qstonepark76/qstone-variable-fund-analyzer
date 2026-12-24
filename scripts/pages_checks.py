"""Run the data and browser checks written in pages.yml here, without packaging or deploying anything online."""
import argparse,subprocess,sys,textwrap
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
STEPS=("Audit and package derived returns only","Verify updated dashboard with actual released data")

def script(text,name):
    """The `run: |` block of one named step, exactly as the workflow executes it."""
    lines=text.split("\n");i=lines.index("      - name: "+name)
    i=next(n for n in range(i+1,len(lines)) if lines[n]=="        run: |")+1
    out=[]
    for line in lines[i:]:
        if line.strip() and not line.startswith(" "*10):break
        out.append(line)
    return textwrap.dedent("\n".join(out))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--no-install",action="store_true",help="Playwright and its browser are already installed")
    a=p.parse_args()
    text=(ROOT/".github/workflows/pages.yml").read_text(encoding="utf-8")
    for name in STEPS:
        body=script(text,name)
        if a.no_install:body="\n".join(x for x in body.split("\n") if not x.startswith(("python3 -m pip ","python3 -m playwright ")))
        print("== "+name,flush=True)
        code=subprocess.run(["bash","-e","-c",body],cwd=ROOT).returncode
        if code:return code
    return 0
if __name__=="__main__":sys.exit(main())
