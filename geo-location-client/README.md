# geo-location 本地客户端

调用远端服务 `https://api-us.llminfo.site/geo-location`（服务本身部署在服务器端，本目录只是本地调用客户端，无需额外依赖，Python 3 标准库即可）。

凭据放在 `.env`（已被 `.gitignore` 排除）。

```bash
python3 resolve.py --health
python3 resolve.py --lat 1.2872112 --lon 103.8526032 --radius 100 --limit 20
python3 resolve.py --address "A Great Emporium, Singapore"
python3 resolve.py --batch sample_input.csv
```

批量 CSV 列名固定为 `COUNTRY,原文,要素,POINT_X,POINT_Y`，其中 **POINT_X = 经度**、**POINT_Y = 纬度**，输出 Markdown 表格并追加「译文」「说明备注」两列。
