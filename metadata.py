import os
import json

# from config import DOWNLOAD_BASE_DIR
import config



def save_metadata(selected, selected_products):
    date = selected["date"]

    date_dir = os.path.join(
        config.DOWNLOAD_BASE_DIR,
        date
    )

    os.makedirs(date_dir, exist_ok=True)

    metadata_path = os.path.join(
        date_dir,
        "metadata.json"
    )

    # Išsaugome jau egzistuojančius metaduomenis
    metadata = {}

    if os.path.isfile(metadata_path):
        with open(metadata_path, "r", encoding="utf-8") as file:
            metadata = json.load(file)

        if not isinstance(metadata, dict):
            raise RuntimeError(
                "Netinkamas metadata.json formatas."
            )

    new_product_ids = [
        str(product["id"])
        for product in selected_products
    ]

    old_product_ids = metadata.get("product_ids")

    # Jei produktų rinkinys pasikeitė,
    # ankstesnis validavimas nebegalioja.
    if (
        old_product_ids is not None
        and set(old_product_ids) != set(new_product_ids)
    ):
        metadata["validated"] = False
        metadata["cleanup_complete"] = False

    metadata.update({
        "date": date,
        "coverage": selected["coverage"],
        "cloud": selected["cloud"],
        "selected_products": len(selected_products),
        "product_ids": new_product_ids,
    })

    temp_path = metadata_path + ".tmp"

    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(
            metadata,
            file,
            indent=4,
            ensure_ascii=False
        )

    os.replace(temp_path, metadata_path)

    print(f"Metadata išsaugota: {metadata_path}")


def set_validation_status(date, validated):

    date_dir = os.path.join(
        config.DOWNLOAD_BASE_DIR,
        date
    )

    metadata_path = os.path.join(
        date_dir,
        "metadata.json"
    )

    if not os.path.exists(metadata_path):
        print(
            f"Metadata failas nerastas: {metadata_path}"
        )
        return False

    try:

        with open(
            metadata_path,
            "r",
            encoding="utf-8"
        ) as file:

            metadata = json.load(file)

        metadata["validated"] = validated

        with open(
            metadata_path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                metadata,
                file,
                indent=4,
                ensure_ascii=False
            )

        return True

    except Exception as error:

        print(
            f"Nepavyko atnaujinti metadata: {error}"
        )

        return False