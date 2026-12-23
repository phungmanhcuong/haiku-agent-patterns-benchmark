# Contributing

This repository holds the record of a finished benchmark. Corrections and questions about the results are welcome.

## Check your change

```bash
git clone https://github.com/phungmanhcuong/haiku-agent-patterns-benchmark && cd haiku-agent-patterns-benchmark
python3 -m pip install pytest
python3 -m pytest -q     # links, and the files the README names
```

The harness needs a Linux host with systemd and root, and a full run costs about as much as the README says. It is not
needed for a pull request.

## Rules

- **Do not edit `results/` by hand.** `analysis/` writes these files.
- **A new claim names its rows** in `results/runs.csv`.
- **New runs go beside the old ones**, with the model, the effort and the date. Old rows stay as they are.
