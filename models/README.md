# CityRisk ML drop — file manifest

Produced on Kaggle, 2026-10-31, seed 42. HAI and MSU ran in one session,
the CVE model in another; this manifest covers the merged drop as swapped in.

Regenerate: `ml/notebooks/p3_1_hai_anomaly.ipynb`, `p3_2_msu_classifier.ipynb`,
`p3_3_cve_model.ipynb` (attach HAI 21.03 and the MSU mirror; the CVE notebook
fetches NVD 2.0 and KEV itself), then `python -m ml.lr_table build` per model.

| Path | sha256 | bytes |
|---|---|---|
| `data/city/replay/hai_test4.parquet` | `53156b7371b9d78227c3abda07d655a9072d7257637afced14ab74172e8c84b9` | 74147 |
| `data/city/replay/hai_test5.parquet` | `661f23068729b26a1b1322119b55a57ea957909a444fc2370cf67df85af16216` | 173890 |
| `data/city/replay/msu_data10.parquet` | `445667c63a0a00accf700f24929bd6d03a6560d7352f3a3270d0606da8254099` | 70841 |
| `data/city/replay/msu_data4.parquet` | `50189f00b2b0ca31714909e36a078ec05a0ced0e1192b5ae4c49adbacca89cf1` | 67125 |
| `data/city/replay/msu_data5.parquet` | `31af016662bfa4a5c956f83571be4885042aff7adcdf278bfb3e8161cad44bcf` | 66538 |
| `ml/out/cve_metrics.json` | `ef66c44e9df5acb0f8101d73969049a81f351eeeee5e2989dc1975093eef54cd` | 183 |
| `ml/out/cve_shap.png` | `e2cf7c14009d596cdb89d3832ea9a95a067cd922b7af169c54ac66c22934740d` | 128418 |
| `ml/out/cve_splits.json` | `64906bcacf6f3f7a1fad7b545b8f6a15a551500330f086b508fec67eb90de45d` | 2239 |
| `ml/out/hai_calib.parquet` | `6ab9fa1d19646e6960a28ed1e44e0bc54c3785dfd9fcaa9a6232cab01f202401` | 268021 |
| `ml/out/hai_metrics.json` | `76e19371bf555857aafb0e14e8f1b6133144a21de2f87a2625186c4a5346a257` | 159 |
| `ml/out/hai_splits.json` | `73db07e7760965b1230d2046b11b0e24c6e3ce0fa6a6db17961327bcc63e95d9` | 313 |
| `ml/out/msu_calib.parquet` | `bd67373828f8a5489f9fab29596a6b9544dc36ca9f56fa4ad166ca90006e77a3` | 148746 |
| `ml/out/msu_metrics.json` | `132bf38f0afe38e688b18f0dc5e7ac199839efa479fa0017f59cba6a6ac311a9` | 186 |
| `ml/out/msu_splits.json` | `8c273f6c58219e1225374930518e5c35c47eda35ebb403db46028e24c236507c` | 375 |
| `models/ENV.json` | `a694db73aaf94471205b7d8d2f6c2858fea16569787b1e9ff182ab8230189d91` | 225 |
| `models/MODEL_CARD.md` | `7688cd62005e740f2e1e9851467736e5e1650c43be1074f08030f69353db3204` | 6688 |
| `models/cve_model_predictions.json` | `34cee39e964bb0a8d38d3efaf6c6249b5df3e19a1029bc9c7dc1d3db33efb49f` | 1226 |
| `models/cve_xgb.json` | `ced7b385bed3f9ee895bca83102d1bbb1f00fd3771f76df757097921bc32184d` | 1023361 |
| `models/lr_table.json` | `0f1cde15e89fe7a7c5e22a5105cde10798a674f9a3d98aba478c02df442e537b` | 2028 |
| `models/metrics.json` | `25bc76f94af648f6ba3e07f1b8757848d67c2a6b269437fe471a47ad77a6cbc7` | 615 |
| `models/splits.json` | `5d9898aad22b13fc5e3e472796b558252a9455376b3928d4372dbd60058bf549` | 3302 |
