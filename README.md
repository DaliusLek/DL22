# DL – palydovinių duomenų atsisiuntimo ir apdorojimo programa

Programa skirta Sentinel-2 palydovinių duomenų paieškai, atsisiuntimui, apdorojimui ir analizei pagal pasirinktą teritoriją.

## Sistemos reikalavimai

- Windows 10 arba Windows 11 (64 bitų).
- Python 3.14.
- QGIS 3.44.12 LTR.
- Interneto ryšys.
- Copernicus Data Space Ecosystem paskyra.
- Pakankamai laisvos vietos palydoviniams duomenims saugoti.

## 1. Python diegimas

Atsisiųsti ir įdiegti Python:

https://www.python.org/downloads/

Diegiant rekomenduojama įtraukti Python į PATH.

Patikrinti, ar Python įdiegtas:

```powershell
py --version
```

## 2. QGIS diegimas

Atsisiųsti ir įdiegti QGIS:

https://qgis.org/download/

Šiuo metu programa sukonfigūruota naudoti QGIS 3.44.12, įdiegtą kataloge:

```text
C:\Program Files\QGIS 3.44.12
```

Naudojant kitą QGIS versiją arba diegimo vietą, reikia atitinkamai pakeisti kelius `qgis_runner.py` faile.

## 3. Projekto atsisiuntimas

GitHub projekto puslapyje pasirinkti **Code → Download ZIP**.

Išarchyvuoti atsisiųstą archyvą ir atidaryti terminalą pagrindiniame projekto kataloge.

## 4. Python bibliotekų diegimas

Sukurti virtualią Python aplinką:

```powershell
py -3.14 -m venv .venv
```

Atnaujinti paketų diegimo įrankį:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
```

Įdiegti reikalingas bibliotekas:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 5. Programos paleidimas

Pagrindiniame projekto kataloge įvykdyti komandą:

```powershell
.\.venv\Scripts\python.exe sentinellt_launcher.py
```

## 6. Copernicus paskyra

Neturint Copernicus paskyros, ją galima susikurti:

https://dataspace.copernicus.eu/

## 7. Pirmasis programos paleidimas

- Pasirinkti duomenų saugojimo katalogą.
- Pasirinkti norimą teritoriją.
- Nustatyti paieškos laikotarpį ir filtrus.
- Atlikti palydovinių duomenų paiešką.
- Pasirinkti norimą datą ir atsisiųsti produktus.
- Atsisiųstus produktus galima apdoroti skiltyje „Turimi duomenys“.

## Programos funkcionalumas

- Sentinel-2 produktų paieška.
- Teritorijų pasirinkimas.
- Debesuotumo ir teritorijos padengimo filtravimas.
- Palydovinių duomenų atsisiuntimas.
- Rastrinių duomenų apkarpymas.
- NDVI, NDMI ir BSI indeksų skaičiavimas.
- Apdorotų duomenų validacija.
- Atsisiuntimo ir apdorojimo progreso stebėjimas.