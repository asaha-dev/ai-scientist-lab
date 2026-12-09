from pathlib import Path
from textwrap import dedent

import pytest

from biotech_landscape.dataset import DataError, Problem, load_dataset

SEGMENTS = """
- id: builders
  group: pharma
  name: Builders
  blurb: Own compute; build in-house models
- id: design-models
  group: biotech
  name: Design models
  blurb: Structure to binder or molecule
"""

LILLY = """
id: lilly
name: Eli Lilly
short: Lilly
group: pharma
segment: builders
"""

INSILICO = """
id: insilico
name: Insilico Medicine
short: Insilico
group: biotech
segment: design-models
"""

DEALS = """
- id: lilly-insilico-2026
  pharma: lilly
  partner: insilico
  announced: 2026-03
  deal_types: [asset-licence]
  layer: Small molecule
  area: Undisclosed
  upfront: {millions: 115}
  status: verified
  sources:
    - {label: CNBC, url: "https://www.cnbc.com/x"}
  last_checked: 2026-11-08
- id: lilly-acme-2022
  pharma: lilly
  partner: Acme Bio
  announced: 2022
  deal_types: [data-licence]
  layer: Data
  area: Oncology
  status: memory
  last_checked: 2026-11-08
"""


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dedent(text).lstrip(), encoding="utf-8")


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """A small, valid data directory that tests then break in one place."""
    write(tmp_path, "segments.yaml", SEGMENTS)
    write(tmp_path, "orgs/lilly.yaml", LILLY)
    write(tmp_path, "orgs/insilico.yaml", INSILICO)
    write(tmp_path, "deals.yaml", DEALS)
    return tmp_path


def problems_in(data_dir: Path) -> list[Problem]:
    with pytest.raises(DataError) as excinfo:
        load_dataset(data_dir)
    return excinfo.value.problems


def test_valid_data_loads(data_dir: Path) -> None:
    dataset = load_dataset(data_dir)
    assert set(dataset.orgs) == {"lilly", "insilico"}
    assert dataset.segments["builders"].name == "Builders"
    assert [d.id for d in dataset.deals] == ["lilly-insilico-2026", "lilly-acme-2022"]
    assert dataset.deals[1].announced == "2022"  # bare YAML year read as text
    assert dataset.compute == () and dataset.assets == ()  # missing files are empty


def test_empty_directory_is_an_empty_dataset(tmp_path: Path) -> None:
    dataset = load_dataset(tmp_path)
    assert dataset.orgs == {} and dataset.deals == ()


def test_missing_directory_is_not_a_data_problem(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="not found"):
        load_dataset(tmp_path / "nope")


def test_all_problems_are_reported_together(data_dir: Path) -> None:
    write(
        data_dir,
        "compute.yaml",
        """
        - id: lilly-pod
          org: lily
          system: LillyPod
          gpus: 0
          ownership: owned
          status: memory
          last_checked: 2026-11-08
        """,
    )
    write(data_dir, "orgs/insilico.yaml", INSILICO.replace("design-models", "nope"))
    found = [str(p) for p in problems_in(data_dir)]
    assert any("compute.yaml  lilly-pod  gpus:" in p for p in found)
    assert any("orgs/insilico.yaml  insilico  segment: unknown" in p for p in found)
    assert len(found) == 2  # the invalid record isn't also checked for its org


def test_validation_error_names_file_record_and_field(data_dir: Path) -> None:
    write(data_dir, "deals.yaml", DEALS.replace("millions: 115", "millions: -1"))
    [problem] = problems_in(data_dir)
    assert (problem.file, problem.record) == ("deals.yaml", "lilly-insilico-2026")
    assert problem.message.startswith("upfront.millions:")


def test_duplicate_yaml_key_is_rejected(data_dir: Path) -> None:
    write(data_dir, "orgs/lilly.yaml", LILLY + "short: Lilly again\n")
    [problem] = problems_in(data_dir)
    assert problem.file == "orgs/lilly.yaml"
    assert "duplicate key 'short'" in problem.message
    assert "line 6" in problem.message


def test_invalid_yaml_is_reported_not_raised(data_dir: Path) -> None:
    write(data_dir, "regulatory.yaml", "- id: [unclosed\n")
    [problem] = problems_in(data_dir)
    assert problem.file == "regulatory.yaml"
    assert problem.message.startswith("invalid YAML: line")


def test_list_file_must_hold_a_list(data_dir: Path) -> None:
    write(data_dir, "regulatory.yaml", "id: not-a-list\n")
    [problem] = problems_in(data_dir)
    assert problem.message == "expected a list of records"


def test_duplicate_ids_in_a_file(data_dir: Path) -> None:
    write(
        data_dir, "deals.yaml", DEALS.replace("lilly-acme-2022", "lilly-insilico-2026")
    )
    [problem] = problems_in(data_dir)
    assert (problem.record, problem.message) == ("lilly-insilico-2026", "duplicate id")


@pytest.mark.parametrize("name", ["deal.yaml", "deals.yml", "notes.yaml"])
def test_unrecognised_yaml_file_is_an_error(data_dir: Path, name: str) -> None:
    write(data_dir, name, "[]\n")
    [problem] = problems_in(data_dir)
    assert problem.file == name and "unrecognised file" in problem.message


def test_other_files_are_ignored(data_dir: Path) -> None:
    (data_dir / "papers.db").write_bytes(b"sqlite")
    write(data_dir, "README.md", "# data\n")
    load_dataset(data_dir)


def test_org_id_must_match_filename(data_dir: Path) -> None:
    write(data_dir, "orgs/lilly.yaml", LILLY.replace("id: lilly", "id: eli-lilly"))
    found = problems_in(data_dir)
    assert (
        Problem(
            "orgs/lilly.yaml", "eli-lilly", "id does not match filename 'lilly.yaml'"
        )
        in found
    )


def test_segment_must_be_in_the_orgs_group(data_dir: Path) -> None:
    write(data_dir, "orgs/lilly.yaml", LILLY.replace("builders", "design-models"))
    [problem] = problems_in(data_dir)
    assert "is a biotech segment, but this org is pharma" in problem.message


def test_slug_shaped_partner_must_be_a_known_org(data_dir: Path) -> None:
    write(
        data_dir, "deals.yaml", DEALS.replace("partner: insilico", "partner: insilco")
    )
    [problem] = problems_in(data_dir)
    assert problem.message.startswith("partner: unknown org 'insilco'")


def test_display_name_partner_needs_no_profile(data_dir: Path) -> None:
    deal = load_dataset(data_dir).deals[1]
    assert deal.partner == "Acme Bio" and not deal.partner_is_org


def test_invalid_org_profile_does_not_cascade(data_dir: Path) -> None:
    # Insilico's profile is broken, but deals pointing at it shouldn't add
    # "unknown org" noise: the file exists, it's just invalid.
    write(
        data_dir, "orgs/insilico.yaml", INSILICO.replace("group: biotech", "group: x")
    )
    [problem] = problems_in(data_dir)
    assert problem.file == "orgs/insilico.yaml" and problem.message.startswith("group:")


def test_unknown_developer_slug_on_asset(data_dir: Path) -> None:
    write(
        data_dir,
        "assets.yaml",
        """
        - id: x-asset
          name: X-1
          developer: nobody-bio
          indication: Asthma
          stage: phase-1
          status: memory
          last_checked: 2026-11-08
        - id: y-asset
          name: Y-1
          developer: Nimbus/Schrödinger → Takeda
          indication: Psoriasis
          stage: regulatory-review
          status: memory
          last_checked: 2026-11-08
        """,
    )
    [problem] = problems_in(data_dir)
    assert problem.record == "x-asset" and "unknown org 'nobody-bio'" in problem.message
