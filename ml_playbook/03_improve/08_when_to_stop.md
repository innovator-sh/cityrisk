# When to stop improving and package

## Stop signals (any two of these)
- The remaining loss bars are each below the paired noise of the validation, or have no evidence in the
  data (empty fields, pure aliases).
- The last three experiments were within noise.
- The next candidate needs more compute than the time left, with no margin for a failed run.
- An oracle experiment shows the ceiling of the next idea is < 0.001.
- The secondary judging criteria (candidate-set size, reproducibility, documentation) are not yet in order.

## Do not stop because of
- A single disappointing leaderboard result when the validation says the change is real (check the
  validation's test-likeness first).
- Fatigue with a working idea whose next step is cheap (a veto grid on saved scores takes minutes).

## Before the deadline, in this order
1. Freeze the best validated configuration; archive its outputs with config and git hash.
2. Run the organiser's validator and your own on the exact files to be shipped.
3. Update the write-up numbers from `reports/ablation.md` (including negatives and "not run" rows).
4. Rebuild the package with the script; open the zip; check the file list, the team line, the hashes.
5. Push everything to the repository.
6. Leave the last hour for uploads, not experiments.

## Post-deadline
Fresh-venv reproduction on another machine; write the "what we would do next" section from the loss
decomposition; convert the project's lessons into this playbook.
