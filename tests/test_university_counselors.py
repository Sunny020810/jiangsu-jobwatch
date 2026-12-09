from datetime import date
import json
from pathlib import Path

from bs4 import BeautifulSoup
import yaml

from jobwatch.match import analyze, find_schools, is_recruit_title
from jobwatch.pipeline import Health, Runner
from jobwatch.report import build_html
from jobwatch.state import State


ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
SCHOOLS = yaml.safe_load((ROOT / "schools.yaml").read_text(encoding="utf-8"))["schools"]


def test_provincial_roster_and_affiliated_colleges(tmp_path):
    runner = Runner(CFG, SCHOOLS, State(str(tmp_path)))
    assert len(runner.school_map) == len(runner.schools) == 175
    assert sum("本科" in s["type"] for s in runner.schools) == 84
    assert len({s["city"] for s in runner.schools}) == 13
    assert runner.school_map["昆山杜克大学"]["type"] == "中外合作本科"
    assert find_schools("苏州大学应用技术学院公开招聘", SCHOOLS) == ["苏州大学应用技术学院"]
    assert find_schools("苏州大学和苏州大学应用技术学院分别招聘", SCHOOLS) == ["苏州大学", "苏州大学应用技术学院"]
    assert runner._portal_keep("东南大学专职辅导员招聘公告", True)
    assert not runner._portal_keep("上海大学专职辅导员招聘公告", True)


def test_counselor_titles_and_attachment_only_roles():
    assert is_recruit_title("东南大学学生工作部公开招聘专职辅导员公告")
    assert is_recruit_title("关于公开招聘学生事务岗位的公告")
    assert not is_recruit_title("学生工作处开展辅导员培训活动")
    assert not is_recruit_title("东南大学面向学生举办企业招聘会")
    for school in ["东南大学", "江苏财会职业学院"]:
        tables = [[["岗位名称", "专业", "学历"], ["专职辅导员", "临床医学", "硕士"]]]
        v = analyze("公开招聘工作人员公告", "", tables, [], 0, SCHOOLS, CFG, school)
        assert v.tier == "C" and "辅导员" in v.roles and v.rows[0].post == "专职辅导员"
    v = analyze("公开招聘思政课专任教师", "联系人为学生工作处辅导员。", [], [], 0, SCHOOLS, CFG, "东南大学")
    assert "辅导员" not in v.roles


def test_aggregate_table_uses_employer_and_supported_rows():
    rows = [["招聘单位", "岗位名称", "学历", "专业"],
            ["上海某学校", "专职辅导员", "硕士", "专业不限"],
            ["南京大学金陵学院", "专任教师", "硕士", "数学"]]
    result = analyze("江苏省事业单位统一招聘公告", "含专职辅导员招聘", [rows], [], 0, SCHOOLS, CFG)
    assert result.schools == ["南京大学金陵学院"] and "辅导员" not in result.roles
    rows[2][1] = "专职辅导员"
    result = analyze("江苏省事业单位统一招聘公告", "", [rows], [], 0, SCHOOLS, CFG)
    assert result.schools == ["南京大学金陵学院"] and "辅导员" in result.roles


def test_saved_items_do_not_require_a_finance_match_for_the_counselor_view():
    base = dict(tier="C", url="https://example.org/a", school="东南大学", first_seen="2026-12-09")
    examples = [dict(base, title="东南大学招聘专职辅导员"),
                dict(base, title="东南大学招聘教师", roles=["辅导员"]),
                dict(base, title="东南大学辅导员笔试通知", tier="B", kind="招聘进展")]
    page = build_html(examples, set(), Health(), CFG, date(2026, 12, 9))
    dom = BeautifulSoup(page, "lxml")
    assert dom.select_one('button[data-t="COUNSELOR"]')
    items = {i["title"]: i for i in json.loads(dom.select_one("#payload").string)["items"]}
    assert items[examples[0]["title"]]["roles"] == ["辅导员"]
    assert items[examples[1]["title"]]["roles"] == []
    assert items[examples[2]["title"]]["progress"]
