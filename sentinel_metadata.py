
from pathlib import Path
import xml.etree.ElementTree as ET


BAND_IDS = {
    "B01": 0,
    "B02": 1,
    "B03": 2,
    "B04": 3,
    "B05": 4,
    "B06": 5,
    "B07": 6,
    "B08": 7,
    "B8A": 8,
    "B09": 9,
    "B10": 10,
    "B11": 11,
    "B12": 12,
}


def read_reflectance_metadata(xml_path):
    xml_path = Path(xml_path)

    if not xml_path.is_file():
        raise FileNotFoundError(
            f"Sentinel-2 metaduomenys nerasti: {xml_path}"
        )

    root = ET.parse(xml_path).getroot()

    def local_name(element):
        return element.tag.split("}")[-1]

    quantification = None
    offsets = {}

    for element in root.iter():
        name = local_name(element)

        if name == "BOA_QUANTIFICATION_VALUE":
            quantification = float(element.text)

        elif name == "BOA_ADD_OFFSET":
            band_id = int(element.attrib["band_id"])
            offsets[band_id] = float(element.text)

    if quantification is None or quantification <= 0:
        raise ValueError(
            "XML faile nerastas tinkamas "
            "BOA_QUANTIFICATION_VALUE."
        )

    return {
        "quantification": quantification,
        "offsets": offsets,
    }


def get_band_offset(metadata, band_name):
    band_code = band_name.split("_")[0]

    if band_code not in BAND_IDS:
        raise ValueError(
            f"Nežinoma spektrinė juosta: {band_code}"
        )

    band_id = BAND_IDS[band_code]

    if band_id not in metadata["offsets"]:
        raise ValueError(
            f"XML faile nėra {band_code} poslinkio."
        )

    return metadata["offsets"][band_id]
