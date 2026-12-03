import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def config_environment_names() -> set[str]:
    source = (ROOT / "bigbucks" / "config.py").read_text()
    return set(re.findall(r'_(?:env|bool|int)\(\s*"([A-Z0-9_]+)"', source))


def test_env_example_documents_every_configured_environment_variable():
    example = (ROOT / ".env.example").read_text()
    missing = sorted(
        name for name in config_environment_names() if not re.search(rf"^{name}=", example, re.M)
    )
    assert missing == []


def test_configuration_docs_point_to_env_example_as_the_full_list():
    docs = (ROOT / "docs" / "configuration.md").read_text()
    assert "[`.env.example`](../.env.example)" in docs
    assert "full list" in docs


def test_api_docs_expose_contract_stability_details():
    docs = (ROOT / "docs" / "api.md").read_text()
    assert '"corporate_action_frozen": false' in docs
    assert '"field": "optional_input_field"' in docs
    assert "incorrect_password" in docs
