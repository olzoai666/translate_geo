# 地理位置解析服务 API 使用文档

## 1. 服务概览

本服务将地址或经纬度解析为以下信息：

- 解析后的经纬度坐标。
- Google Geocoding 返回的结构化地址。
- 指定范围内的 POI（兴趣点）候选列表。

服务向 Google Maps API 请求简体中文结果（`zh-CN`）。Google 可能因地点数据覆盖情况返回其他语言；POI 的实际返回语言由 `poiCandidates[].name.languageCode` 标明。

## 2. 接入信息

| 项目 | 值 |
| --- | --- |
| 公网基础地址 | `https://api-us.llminfo.site/geo-location` |
| 健康检查 | `GET /healthz` |
| 地理解析 | `POST /v1/resolve` |
| 数据格式 | 请求和响应均为 JSON，UTF-8 编码 |
| API 版本 | `v1` |

完整地址如下：

```text
GET  https://api-us.llminfo.site/geo-location/healthz
POST https://api-us.llminfo.site/geo-location/v1/resolve
```

请使用 HTTPS，不要直接访问服务器的 `8080` 端口。

## 3. 身份验证

除健康检查外，所有业务请求都必须携带 Bearer Token：

```http
Authorization: Bearer <API_AUTH_TOKEN>
```

`API_AUTH_TOKEN` 是本服务的客户端访问凭据，由服务管理员保管和分发。它与 Google Maps API Key 不同：

- 客户端只能使用 `API_AUTH_TOKEN`。
- Google Maps API Key 仅保存在服务端，绝不能发送给客户端或写入前端代码。
- Token 必须放入调用方的密钥管理系统或服务端环境变量，不应提交到代码仓库、日志或工单中。

建议在终端中先设置环境变量：

```sh
export GEO_LOCATION_BASE_URL='https://api-us.llminfo.site/geo-location'
export GEO_LOCATION_API_TOKEN='<API_AUTH_TOKEN>'
```

未携带 Token、Token 错误，或 `Authorization` 格式不是严格的 `Bearer <token>` 时，服务返回 `401 Unauthorized`。

## 4. 健康检查

### 请求

```http
GET /healthz
```

### curl 示例

```sh
curl -sS "$GEO_LOCATION_BASE_URL/healthz"
```

### 成功响应

```json
{
  "status": "ok"
}
```

该接口不需要 Bearer Token，只表示 HTTP 服务正在运行；它不会验证 Google Maps 上游服务是否可用。

## 5. 地理解析

### 请求

```http
POST /v1/resolve
Content-Type: application/json
Authorization: Bearer <API_AUTH_TOKEN>
```

请求体必须是一个 JSON 对象，并且只能使用以下两种定位方式之一：

1. `address`：按地址正向解析。
2. `latitude` 和 `longitude`：按坐标反向解析。

`address` 与经纬度不能同时传入；纬度和经度也不能只传其中一个。

### 请求字段

| 字段 | 类型 | 是否必填 | 规则 | 说明 |
| --- | --- | --- | --- | --- |
| `address` | string | 与经纬度二选一 | 去除首尾空白后不能为空 | 待解析的完整或部分地址。 |
| `latitude` | number | 与 `longitude` 成对必填 | `-90` 到 `90` | 纬度。 |
| `longitude` | number | 与 `latitude` 成对必填 | `-180` 到 `180` | 经度。 |
| `poiRadiusMeters` | number | 否 | 大于 `0`，最大 `50000` | 附近 POI 搜索半径，单位为米，默认 `50`。 |
| `poiLimit` | integer | 否 | `1` 到 `20` | 最多返回多少条 POI 候选，默认 `5`。 |

其他约束：

- 请求体最大应保持在 `1 MiB` 以下。
- 服务拒绝未知字段。
- 请求体中只能有一个 JSON 对象，不能在对象后追加其他 JSON 或文本。
- `poiRadiusMeters` 和 `poiLimit` 即使未传，也会分别使用 `50` 和 `5`。

### 地址解析示例

```sh
curl -sS -X POST "$GEO_LOCATION_BASE_URL/v1/resolve" \
  -H "Authorization: Bearer $GEO_LOCATION_API_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "address": "北京市东城区天安门广场",
    "poiRadiusMeters": 100,
    "poiLimit": 3
  }'
```

### 经纬度解析示例

```sh
curl -sS -X POST "$GEO_LOCATION_BASE_URL/v1/resolve" \
  -H "Authorization: Bearer $GEO_LOCATION_API_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "latitude": 40.714224,
    "longitude": -73.961452,
    "poiRadiusMeters": 100,
    "poiLimit": 1
  }'
```

### JavaScript（服务端）示例

不要在浏览器前端直接保存或发送 Bearer Token。以下示例适用于 Node.js、服务端渲染或受保护的后端服务：

```js
const response = await fetch(
  `${process.env.GEO_LOCATION_BASE_URL}/v1/resolve`,
  {
    method: "POST",
    headers: {
      Authorization: `Bearer ${process.env.GEO_LOCATION_API_TOKEN}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      address: "北京市东城区天安门广场",
      poiRadiusMeters: 100,
      poiLimit: 3,
    }),
  },
);

const payload = await response.json();
if (!response.ok) {
  throw new Error(`${payload.error.code}: ${payload.error.message}`);
}

console.log(payload.resolvedCoordinate);
console.log(payload.poiCandidates);
```

### Python 示例

```python
import os
import requests

response = requests.post(
    f"{os.environ['GEO_LOCATION_BASE_URL']}/v1/resolve",
    headers={
        "Authorization": f"Bearer {os.environ['GEO_LOCATION_API_TOKEN']}",
        "Content-Type": "application/json",
    },
    json={
        "latitude": 40.714224,
        "longitude": -73.961452,
        "poiRadiusMeters": 100,
        "poiLimit": 1,
    },
    timeout=25,
)
response.raise_for_status()
payload = response.json()

print(payload["address"]["formattedAddress"])
```

## 6. 成功响应

成功时返回 `200 OK`。以下示例展示响应结构；实际地址组件和 POI 数量由 Google Maps 数据决定。

```json
{
  "input": {
    "address": "1600 Amphitheatre Parkway, Mountain View, CA"
  },
  "requestedLanguage": "zh-CN",
  "source": "forwardGeocode",
  "resolvedCoordinate": {
    "latitude": 37.4224864,
    "longitude": -122.0855962
  },
  "address": {
    "formattedAddress": "Google Building 41, 1600 Amphitheatre Pkwy, Mountain View, CA 94043美国",
    "components": [
      {
        "longName": "Google Building 41",
        "shortName": "Google Building 41",
        "types": ["premise"]
      }
    ],
    "placeId": "ChIJiSSC8QK6j4AR98Thup8mqTc",
    "matchedLocation": {
      "latitude": 37.4224864,
      "longitude": -122.0855962
    },
    "locationType": "ROOFTOP",
    "types": ["premise", "street_address"],
    "partialMatch": false
  },
  "poiCandidates": [
    {
      "placeId": "ChIJm4OB8QK6j4AR-pERZ-d3Wwc",
      "name": {
        "text": "Google B41",
        "languageCode": "en"
      },
      "formattedAddress": "Google Building 41, 1600 Amphitheatre Pkwy Building 41, Mountain View, CA 94043美国",
      "location": {
        "latitude": 37.4225123,
        "longitude": -122.0855401
      },
      "distanceMeters": 5.73,
      "primaryType": "corporate_office",
      "types": ["corporate_office", "point_of_interest", "establishment"]
    }
  ]
}
```

### 顶层字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `input` | object | 规范化后的原始输入。地址会去除首尾空白。 |
| `requestedLanguage` | string | 固定为 `zh-CN`，表示向 Google 请求的首选语言。 |
| `source` | string | `forwardGeocode` 表示地址解析，`reverseGeocode` 表示坐标解析。 |
| `resolvedCoordinate` | object | 用于 POI 搜索的中心点，包含 `latitude` 和 `longitude`。地址解析时为 Geocoding 返回的坐标；坐标解析时为请求中的坐标。 |
| `address` | object | Google Geocoding 返回的首个地址匹配结果。 |
| `poiCandidates` | array | 附近 POI 候选列表，最多为 `poiLimit` 条。Google 未找到 POI 时可为空数组。 |

### `address` 字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `formattedAddress` | string | Google 格式化后的地址。 |
| `components` | array | 结构化地址组件。每项包含 `longName`、`shortName` 和 `types`。 |
| `placeId` | string | Google Place ID。 |
| `matchedLocation` | object | Geocoding 实际匹配到的位置。坐标反查时它可能与 `resolvedCoordinate` 略有不同。 |
| `locationType` | string | Google 的定位精度类型，例如 `ROOFTOP`。 |
| `types` | array | Google 返回的地址类型列表。 |
| `partialMatch` | boolean | Google 是否将请求视为部分匹配。 |

### `poiCandidates[]` 字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `placeId` | string | POI 的 Google Place ID。 |
| `name.text` | string | POI 显示名称。 |
| `name.languageCode` | string | Google 实际返回名称所使用的语言代码，不一定是 `zh-CN`。 |
| `formattedAddress` | string | POI 的格式化地址。 |
| `location` | object | POI 坐标，包含 `latitude` 和 `longitude`。 |
| `distanceMeters` | number | POI 到 `resolvedCoordinate` 的直线距离，单位为米，四舍五入到两位小数。不是驾车、步行或路线距离。 |
| `primaryType` | string | Google 的主要地点类型；上游未提供时字段可能缺失。 |
| `types` | array | Google 返回的地点类型列表。 |

POI 会按 `distanceMeters` 从近到远排序。两条 POI 距离相同，按 `placeId` 字典序排序。POI 是候选结果，调用方不应仅凭列表第一项就认定它是唯一或确定的地点。

## 7. 错误响应

服务自定义错误的响应格式如下：

```json
{
  "error": {
    "code": "invalid_request",
    "message": "address or latitude and longitude is required"
  }
}
```

| HTTP 状态码 | `error.code` | 常见原因 | 调用方处理建议 |
| --- | --- | --- | --- |
| `400` | `invalid_request` | JSON 格式错误、存在未知字段、地址和经纬度同时传入、经纬度缺失或越界、半径/数量超出范围。 | 修正请求后再提交，不要自动重试原请求。 |
| `401` | `unauthorized` | 缺少 Token、Token 错误或 `Authorization` 格式错误。响应包含 `WWW-Authenticate: Bearer`。 | 检查客户端密钥配置。 |
| `502` | `geocoding_failed` | Google Geocoding API 网络异常、认证失败、配额不足、没有匹配结果或上游返回异常。 | 记录错误；仅对临时网络错误进行有限次数的指数退避重试。 |
| `502` | `poi_search_failed` | Google Places API (New) 网络异常、认证失败、配额不足或上游返回异常。 | 同上。 |

错误消息中的上游内容可能随 Google API 响应变化。请根据 `error.code` 和 HTTP 状态码处理，不要依赖 `message` 的固定文本。

错误的路径或 HTTP 方法由 Go 路由器处理，可能返回 `404 Not Found` 或 `405 Method Not Allowed`。例如，`GET /v1/resolve` 不是有效调用方式。

## 8. 调用建议与限制

- 每次解析会调用 Google Maps 上游服务，可能产生费用。不要对相同地址或坐标进行无缓存的高频重复请求。
- 客户端建议设置至少 `25` 秒的总超时。服务本身对单次 Google HTTP 调用设置了 `10` 秒超时。
- 对 `502` 仅在判断为临时故障时有限重试，并使用指数退避；重试同样可能产生上游调用费用。
- API 没有实现浏览器跨域响应头（CORS）。前端页面应调用自己的后端，再由后端调用本服务；这也避免向浏览器泄露 Bearer Token。
- `requestedLanguage` 表示首选请求语言，而不是所有字段都必然为中文。请读取实际返回内容，尤其是 `name.languageCode`。
- 使用 `placeId` 作为与 Google 服务关联的地点标识，不要把格式化地址或 POI 名称当作唯一主键。

## 9. 运维参考

仅限服务器管理员执行：

```sh
systemctl status geo-location-svc
systemctl restart geo-location-svc
journalctl -u geo-location-svc -f
```

运行时密钥位于服务器的 `/srv/geo-location-svc/geo-location-svc.env`，权限为 `0600`。修改 `GOOGLE_MAPS_API_KEY` 或 `API_AUTH_TOKEN` 后，必须重启服务：

```sh
systemctl restart geo-location-svc
```

部署位置、systemd 配置和公网路由信息见 [SERVER_INFO.md](SERVER_INFO.md)。
