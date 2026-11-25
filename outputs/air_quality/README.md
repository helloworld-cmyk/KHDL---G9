# D6 Air Quality Data & Pre-registration (LO-2.3 & LO-2.4)

Thu muc nay luu du lieu chat luong khong khi cap tram (`NO2` va `PM2.5`, giai doan 2015–2025) va bang dang ky truoc cho bai toan F11.

## Thanh phan hien co

1. **`PREREG_F11.md`** *(LO-2.4, da khoa truoc khi tai du lieu D6)*:
   - Mo hinh hai chieu co dinh theo cap tram (`<= 200 m` tren EPSG:3035) va thanh pho x nam, sai so chuan gom cum theo cap tram, bo 2020–2021 trong uoc luong chinh, nguong toi thieu `>= 30` cap tram, va luat ket luan `"co quan he"`.
2. **`air_quality_stations.parquet`** *(LO-2.3, tao ngoai tuyen tu snapshot `data/external/airquality/`)*:
   - So dong: `2,588` dong `(station_id, city, year)` thuoc `34/35` thanh pho (`2015–2025`), trong do `280` tram duy nhat (`148` tram `traffic`, `132` tram `urban_background`), `1,231` dong co ca `pm25_mean_ugm3`.
   - `data_version`: `96c74e3033e4` (snapshot `2026-11-25`).
   - Cot: `station_id, city, year, no2_mean_ugm3, pm25_mean_ugm3, station_type, lon, lat, source, data_version`.

## Nguon du lieu va quy tac xu ly

- **EEA Air Quality (`eea_airquality`, 29 thanh pho ngoai UK, 2,374 dong):**
  - Tai qua API Azure chinh thuc cua EEA (`eeadmz1-downloads-api-appservice.azurewebsites.net`, `/ParquetFile/urls` + Azure Blob qua `HTTP 206 Range` song song) voi bo du lieu `E1a` (verified, uu tien) va `E2a` (UTD).
  - *Ghi chu ha tang:* Trong giai doan thu thap (25/11/2026), `discomap.eea.europa.eu` / `discodata.eea.europa.eu` tra `502 Bad Gateway` do bien phap phong thu an ninh mang cua EEA, va `ereporting.blob.core.windows.net/downloadservice/metadata.csv` chi chua cac dong cu voi `Longitude`/`Latitude = nan`. Do do ma nguon thu Discomap truoc va fallback sang ban chup Dataflow D chinh thuc tu goi CRAN `EEAaq` (`stations.zip`, `72,150` dong co toa do WGS84 hop le, khop `805/1061` SPO URLs thuoc nhom `traffic` va `background` + `urban`).
  - Chi giu quan sat co `Validity in {1, 2, 3}`, `Value >= 0`, va ty le thu thap trong nam `>= 75%`. Giu nguyen cac tram co `no2_mean_ugm3 > 0` va `lon`/`lat` hop le; `Milan` khong co tram khop cua EEA trong bo URLs/metadata hien co (`34/35` thanh pho dat).
- **DEFRA UK-AIR (`defra_airquality`, 6 thanh pho UK, 214 dong trong Parquet):**
  - Tai bang thong ke nam chinh thuc ENV02 (`NO2_Tables_2025.ods`, `PM25_Tables_2025.ods` qua GOV.UK Content API) va metadata toa do tu UK-AIR SOS (`https://uk-air.defra.gov.uk/sos-ukair/api/v1/stations`, luu y SOS tra `[lat, lon]` nen da dao ve `(lon, lat)`).
  - *Ranh gioi London:* Anh xa tram thuoc Greater London (`33` quan/borough va `London ...`) trong ban kinh `<= 40 km` quanh tam thanh pho de khop pham vi 2,884 may dem cua London (nhat quan voi `LO-2.2`). Mot tram da dong cua khong co toa do SOS (`London Farringdon Street`) van tham gia trung binh cap thanh pho trong `city_year_context.csv` nhung bi loai khoi `air_quality_stations.parquet` theo quy uoc `PREREG_F11.md` (chi ghep cap F11 voi tram co toa do EPSG:4326).

## Tai tao ngoai tuyen

```bash
python -m context_crawl.air_stations \
  --external data/external \
  --output outputs/air_quality/air_quality_stations.parquet
```
