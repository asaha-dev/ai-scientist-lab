# TCGA pilot

Official API: https://docs.gdc.cancer.gov/API/Users_Guide/Search_and_Retrieval/

After uv sync --all-packages:

    uv run python scripts/tcga.py plan --manifest luad-rna.json
    uv run python scripts/tcga.py fetch --manifest luad-rna.json --max-gb 1
    uv run python scripts/tcga_rna.py --manifest luad-rna.json --output luad-pilot

Open access only. Manifests retain GDC status and file checksums. Completed downloads are reused; partial files restart. RNA pilot exports raw counts TSV, file/case mapping, source manifest and basic QC. Versioned Ensembl IDs are preserved. Splits are deterministic by case, not stratified; small pilots may have empty splits. No claim of representative sampling or validated aliquot linkage. Mutation, copy number and clinical discovery are supported but normalization is pending. Parquet conversion and full-cohort memory-efficient processing are pending. Verify source terms and live schemas before acquisition. No actual data is committed.
