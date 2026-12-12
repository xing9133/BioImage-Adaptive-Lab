# Stage 4 real-image regression (2026-12-12)
- Local source copy of algorithms/seed.py matches repository Git blob 3284298e6bec72be5d73e55b73f50cd94497488b.
- Local copy of algorithms/ihc_legacy.py matches Git blob 5fc3d12550b566e3ede386a654d36e56fb3379bb.
- Four original RGB(A) fluorescence TIFF images: default N/C strategy reproduced all cell counts and mean per-cell ratios (absolute tolerance 1e-10).
- Eight unique Transwell WEBP images: candidate counts and positive-area pixel totals reproduced the historical set exactly; duplicate files excluded by SHA256. The four migration files also correspond to the prior filename-level verification table; invasion files were compared as the historical count/area set. Both Transwell entries share the same algorithm implementation.
- Alternative N/C strategy 1 completed on all four TIFF fields; changed ROI allocation and included cell count. No claim of superiority, no manual reference annotations. Default remains strategy 0.
- Local environment uses scikit-image 0.26, which emitted deprecation warnings; this is not the target pinned Windows environment. No experimental images, names, group assignments or quantitative values committed.
- Previous external package audit dual-platform run 48919973379 passed. Linux Docker integration 48920473471 and core tests 48920473516 passed for commit 085972dbe0282e4956c643445632010d11c8df15. New expanded end-to-end test added in subsequent commit; verify separately.
- Biological accuracy, actual Windows Docker Desktop, full GUI visual acceptance and external package freezing remain open.
