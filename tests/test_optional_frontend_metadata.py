from importlib.metadata import PackageNotFoundError
from electrochem import report

def test_missing_streamlit_metadata(monkeypatch):
    def missing(name):
        raise PackageNotFoundError(name)
    monkeypatch.setattr(report, 'version', missing)
    assert report.optional_streamlit_version() is None

def test_installed_streamlit_metadata(monkeypatch):
    monkeypatch.setattr(report, 'version', lambda name: '1.2.3')
    assert report.optional_streamlit_version() == '1.2.3'
