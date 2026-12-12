"""Display metadata only; execution always uses original algorithm catalogs."""
CATALOG = {
    "migration": {"name":"Transwell · 迁移", "version":"1.0.2-candidate", "scope":"2048×1536 RGB 8-bit / 结晶紫", "warning":"候选核计数不是人工真值；膜孔干扰需复核。"},
    "invasion": {"name":"Transwell · 侵袭", "version":"1.0.2-candidate", "scope":"2048×1536 RGB 8-bit / 结晶紫", "warning":"与迁移共用算法；Matrigel 残留需复核。"},
    "nc": {"name":"免疫荧光 · 核质比", "version":"1.1.0-candidate", "scope":"850×850 RGB(A) 8-bit TIFF / R目的蛋白 G鬼笔环肽 B DAPI", "warning":"默认核周胞质代理；可选绿色信号引导分水岭候选；未扣除背景；勿用于独立原始通道或其他尺度。"},
    "ihc": {"name":"免疫组化 · H-score", "version":"1.0.2-candidate", "scope":"8-bit RGB H-DAB / 历史40×肺组织参数", "warning":"核周矩形近似，可能混入邻近细胞；跨批次需校准。"}
}

