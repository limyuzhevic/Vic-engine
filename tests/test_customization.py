import glob,json,os,subprocess,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,ROOT)
from customization.validate import validate
def test_examples_valid():
    for p in glob.glob(os.path.join(ROOT,"customization/examples/*.json")):
        errs=validate(json.load(open(p))); assert not errs,(p,errs)
def test_bad_specs():
    assert validate({"kind":"nope","name":"Bad Name"})
    assert validate({"kind":"creature","name":"x","description":"d","parts":[{"name":"a","shape":"pyramid","color":"red"}]})
    assert validate({"kind":"animation","name":"x","description":"d","tracks":[{"target":"a","keys":[[1,[0,0]]]}]})
def test_cli_list_validate():
    r=subprocess.run([sys.executable,"customization.py","validate","customization/examples/dragon.json"],cwd=ROOT,capture_output=True,text=True)
    assert r.returncode==0 and "OK" in r.stdout,r.stdout+r.stderr
if __name__=="__main__":
    test_examples_valid(); test_bad_specs(); test_cli_list_validate(); print("ALL PASSED")
