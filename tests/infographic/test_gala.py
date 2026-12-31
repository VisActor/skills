import json
import runpy
import shutil
from pathlib import Path

import pytest


@pytest.fixture
def installed(tmp_path):
    source = Path(__file__).resolve().parents[2] / 'skills' / 'infographic'
    folder = shutil.copytree(source, tmp_path / 'infographic')
    return runpy.run_path(str(folder / 'scripts' / 'gala.py'))


def test_copied_program(installed):
    template = installed['TEMPLATE']
    program = installed['load_program'](template.with_name('gala.example.json'))
    assert [row['no'] for page in program['pages'] for row in page] == ['00', '01', '02']
    assert template.read_text(encoding='utf-8').count('__PROGRAM__') == 1


@pytest.mark.parametrize('count', [0, 11])
def test_page_limits(installed, tmp_path, count):
    data = installed['load_program'](installed['TEMPLATE'].with_name('gala.example.json'))
    data['pages'][1] *= count
    path = tmp_path / 'program.json'
    path.write_text(json.dumps(data), encoding='utf-8')
    with pytest.raises(ValueError, match='第 2 页'):
        installed['load_program'](path)


def test_existing_render_is_preserved(installed, tmp_path):
    shutil.copyfile(installed['TEMPLATE'].with_name('gala.example.json'), tmp_path / 'program.json')
    output = tmp_path / 'render'
    output.mkdir()
    previous = output / '01.png'
    previous.write_bytes(b'old')
    with pytest.raises(FileExistsError):
        installed['render'](tmp_path, None)
    assert previous.read_bytes() == b'old'


def test_collection_index(installed, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(installed["TEMPLATE"].parents[1] / "scripts"))
    import collection

    stations = []
    for name, kind in [("one", "节目单"), ("two", "阵容节选")]:
        folder = tmp_path / name
        folder.mkdir()
        shutil.copyfile(installed["TEMPLATE"].with_name("gala.example.json"), folder / "program.json")
        stations.append(dict(dir=name, kind=kind, name=name, time="20:00"))
    data = dict(title="跨年", year="2027", subtitle="两台", note="北京时间", stations=stations)
    path = tmp_path / "collection.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    plan = collection.plan(tmp_path)
    assert [s["range"] for s in plan["stations"]] == ["02–03", "04–05"]
    assert collection.guides(plan, 0)[-1]["cue"].endswith("two")
    assert collection.guides(plan, 1)[0]["kind"] == "阵容节选"
    stations[1]["dir"] = "one"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        collection.plan(tmp_path)
