# PS5 storage compatibility reports

Run the offline reporter on a computer with Python 3.9 or later. Each report records the exact PS5 system version and console model entered by the tester, the storage type, Sony's documented behavior and any separately observed result.

```sh
python3 tools/ps5_storage_report.py --system-version 14.23 --model CFI-2016 \
  --storage m2-expansion-slot --output storage-report.json
```

Use `--result passed` or `--result failed` together with `--evidence "What I tested and what happened"` to record an actual storage check. The default is `untested`. Reports capture storage behavior for the specified setup. They make no assertion about etaHEN payload compatibility.

Use `--evidence-file storage.log` when recording a report to include the file name, byte count, and SHA-256. The tool reads the log locally and saves its fingerprint in the report. Verify a saved copy by passing the report and the log. A renamed copy matches if its contents match, and a mismatch exits with an error.

```sh
python3 tools/ps5_storage_report.py --verify-evidence storage-report.json archived-storage.log
```

Compare two saved reports for the same console model and storage type to see the original firmware versions, evidence and whether the recorded result changed.

```sh
python3 tools/ps5_storage_report.py --compare storage-before.json storage-after.json
```

See [OtherOS-For-PS5](https://github.com/Liamsitbon/OtherOS-For-PS5) for portable guest media and [PS5-VM](https://github.com/Liamsitbon/PS5-VM/tree/main/ConsoleApp) for the PS5 guest console project.
