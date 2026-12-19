# Held-out cyclic voltammetry validation

Run the synthetic reference from the repository root.

```bash
python inference_cli.py held-out examples/heldout_cv/experiment.json \
  --out results/heldout_cv/report.json \
  --bundle results/heldout_cv/evidence.zip
```

In Streamlit, expand **Experimental CV import, matched blank correction and joint scan-rate fitting**. Select **Held-out validation**, select **Synthetic reference**, and run the validation. The result includes the CV overlay, residuals, peak errors, and observed variability across the two held-out replicates.

The reference fits `k0` and EC loss at 50 and 150 mV/s. It predicts both 100 mV/s replicates with the same fitted parameters. The inputs were generated with a planar solver, a fixed seed, separate matched backgrounds, and simulated current noise. The known values are `k0 = 2e-5 m/s` and `EC loss = 0.08 s⁻¹`. The error limits in [experiment.json](experiment.json) apply to this synthetic example. The [recorded result](reference_result.json) reports the error for each replicate. Regenerate the input files with `python examples/heldout_cv/generate.py`.

## Use your own scans

1. Set the shared experiment conditions and import CSVs with `time_s,potential_V,current_A` columns. Use three or more distinct scan rates and record each scan's rate. Time starts at zero and covers the configured waveform. Use the same cell, reference, preparation, waveform, and fixed model inputs across rates.
2. Supply a matched blank for every scan to compare blank-corrected currents. Otherwise, omit the blanks and compare raw currents. The existing negligible-iR requirement applies to both fitting and scoring blank-corrected currents.
3. Select one entire scan rate to hold out, including every replicate at that rate. Enter your error limits before the run, or leave scoring off to report the errors without an acceptance verdict.
4. Download the ZIP to retain the original CSVs, model inputs, fit, scoring traces, and report. Extract the ZIP and pass its `experiment.json` to the same CLI command to replay the run.

CLI manifests use the same format as the bundled example. Each scan entry contains `config` and `csv` paths relative to the manifest, with optional `label`, `blank`, and `noise_sigma_A` fields. Limits are expressed in A and V. The report compares waveform RMSE and the absolute current and potential errors of the first-cycle anodic and cathodic peaks. An unresolved peak leaves that metric unavailable. Replicate SD describes observed current variability on the shared time interval.

The example verifies the software workflow with known inputs. Experimental validation requires independent measurements and limits set for the experiment.
