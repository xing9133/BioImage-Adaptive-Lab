# BioImage Adaptive Lab
科研图像自适应定量工作站 · Stage 1 / v0.2.0-dev

CPU-first, offline-first, Windows desktop target. This project is independent of BioImage-Quant-Pro.

## 开始使用（开发版）
Python 3.11:
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```
命令行：`python engine.py nc output image.tif`（可指定多张图片；算法 ID: nc, migration, invasion, ihc）。

## 已有候选算法
- Transwell migration/invasion: 2048×1536, 8-bit RGB crystal violet; color segmentation and LoG candidate count.
- Nuclear/cytoplasmic fluorescence: 850×850, 8-bit RGB composite TIFF, R target/G phalloidin/B DAPI; perinuclear cytoplasm approximation.
- IHC H-score: H-DAB color deconvolution and perinuclear DAB; calibrated for historical 40× lung images. Not a generic IHC gold standard.

All are candidates; reproducibility is not accuracy validation. No original experimental image or unpublished result is committed. Keep acquisition and algorithm version identical within each experiment. Outputs include masks/overlays, measurements and run fingerprint. No network calls. Never execute untrusted AI-generated scripts outside a real sandbox.

## Roadmap
1. Core runner, source/parameter provenance, seed algorithms (initial implementation).
2. Desktop preview, channel inspection, zoom, manual correction, usability tests.
3. Manual ChatGPT review bundle import/export and version registry.
4. Validation against blinded annotations; freeze/rollback and project lock.
5. Optional officially supported AI integration; no browser scraping.
6. Windows packaging and clean-system acceptance. No EXE yet.

Research use only; not clinically validated.

## 本地算法库与冻结版本
详见 [算法库与项目锁定](docs/algorithm-library.md)。外部 ZIP 仅进入隔离区，不会自动执行。命令行运行锁定实验已实现；图形界面接入及实际 Windows 验收待完成。
