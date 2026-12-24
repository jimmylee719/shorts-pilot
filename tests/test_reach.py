"""封面點閱率：自動建報表工作、同一天用新版、加權平均。"""
from shorts_pilot.analytics import reach

HEAD = "date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"


class R:
    def __init__(self, v): self.v = v
    def execute(self): return self.v


class Api:
    def __init__(self): self.made, self.files = [], []
    def jobs(self): return self
    def list(self, jobId=None, pageToken=None):
        return R({"reports": self.files} if jobId else {"jobs": self.made})
    def create(self, body):
        self.made.append({"id": "j1", **body})
        return R({"id": "j1"})
    def reports(self): return self


def test_job_created_once_and_newest_report_wins(monkeypatch, tmp_path):
    monkeypatch.setattr(reach, "FILE", str(tmp_path / "r.json"))
    api = Api()
    texts = {"a": HEAD + "20261225,c,v1,100,0.02\n", "b": HEAD + "20261225,c,v1,300,0.04\n", "c": HEAD + "20261226,c,v1,100,0.08\n", "e": HEAD}
    op = (api, texts.__getitem__)
    assert reach.update("x", op) == 0 and reach.by_video("x") == {}
    api.files = [{"startTime": "d1", "createTime": "2", "downloadUrl": "b"}, {"startTime": "d1", "createTime": "1", "downloadUrl": "a"},
                 {"startTime": "d2", "createTime": "2", "downloadUrl": "c"}, {"startTime": "d3", "createTime": "2", "downloadUrl": "e"}]
    assert reach.update("x", op) == 3 and reach.update("x", op) == 0
    assert len(api.made) == 1
    assert reach.by_video("x") == {"v1": {"impressions": 400, "ctr": 5.0}}


def test_percent_values_are_not_scaled(monkeypatch, tmp_path):
    monkeypatch.setattr(reach, "FILE", str(tmp_path / "r.json"))
    reach._save({"x": {"days": {"d": {"created": "1", "rows": {"v": [100, 5.5]}}}}})
    assert reach.by_video("x")["v"]["ctr"] == 5.5
