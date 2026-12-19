# Recorded inputs for the Gate 2 tests

| File | What it is |
|---|---|
| `example_target.tif` | Bands 11 and 12 of `S2A_MSIL1C_20191120T101321_N0208_R022_T32SKA_20191120T104456`, a 4.4 km window at 20 m around 31.6585 N, 5.9053 E (Hassi Messaoud, Algeria): the plume in Varon et al. 2021, Fig. 2 |
| `example_reference.tif` | The same window of `S2A_MSIL1C_20191004T102031_N0208_R065_T32SKA_20191004T123615`, a no-plume day the paper names |
| `example_second.tif` | The same window of `S2A_MSIL1C_20200918T102031_N0209_R065_T32SKA_20200918T123515`, the paper's second no-plume day |
| `mtd_tl_angles.xml` | The mean Sun and view angle blocks of the target scene's `MTD_TL.xml` |
| `geosfp_answer.txt` | NASA's GEOS-FP server's plain-text answer for the 10 m wind at that place, 10:00 to 11:00 UTC on 2019-11-20 |

The crops were cut from Google's public copy of the ESA Level-1C archive on 2026-12-18 and
keep the original digital numbers; each file's tags hold the product name, the reflectance
scale and the angles. Contains modified Copernicus Sentinel data (2019, 2020), free and open
under the Copernicus licence. The wind is from NASA GMAO's GEOS-FP.

Nothing here comes from Carbon Mapper.
