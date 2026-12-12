# Stage 1 initial verification

## Actual local regression, 2026-12-12
The checked source copy of algorithms/seed.py had Git blob SHA d7bcb83a437d49a6f52ef80fbafd67cb703ef61b, identical to the initial repository commit. The recovered IHC source matched blob SHA 5fc3d12550b566e3ede386a654d36e56fb3379bb after removing the terminal newline.
- Historical N/C: four original images; all four candidate cell counts and mean cell N/C ratios reproduced (tolerance 1e-10).
- Historical migration: four original images; all candidate counts and area pixel totals reproduced exactly.
- Historical invasion: four original images; all candidate counts and area pixel totals reproduced exactly.
- Empty fluorescence synthetic image: zero candidates, missing ratio (not false zero).
- IHC synthetic empty and one-object smoke tests: completed, zero objects/undefined H-score and one object/H-score 200 respectively. Synthetic measurements do not validate biological accuracy.

Environment: Python 3.13.5, NumPy 2.3.5, SciPy 1.17.0, scikit-image 0.26.0, OpenCV 4.13.0.92, tifffile 2026.5.15, Pillow 12.3.0, pandas 2.2.3. The pinned target Python 3.11 environment and PySide6 UI have not yet been tested. Deprecation warnings from scikit-image 0.26 were observed; future version changes require regression.

No original study images, group names or measurements are included here. Accuracy against manual annotation, IHC real-image validation, complete batch-runner integration, desktop interaction, freeze/rollback and Windows packaging remain open. Reproducing past output is not accuracy validation.
