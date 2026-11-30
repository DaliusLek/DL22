import os
import json

# from config import DOWNLOAD_BASE_DIR
import config




def save_metadata(
    selected,
    selected_products,
    dataset_dir,
    dataset_id,
    geometry_hash,
    territory_name="Teritorija",
):
    import hashlib

    date = selected["date"]
    dataset_dir = os.path.abspath(os.fspath(dataset_dir))
    os.makedirs(dataset_dir, exist_ok=True)

    metadata_path = os.path.join(
        dataset_dir,
        "metadata.json"
    )

    product_ids = sorted({
        str(product["id"])
        for product in selected_products
    })

    if not product_ids:
        raise ValueError("Nepasirinktas nė vienas produktas.")

    product_signature = hashlib.sha256(
        json.dumps(
            product_ids,
            separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()

    metadata = {}

    if os.path.isfile(metadata_path):
        with open(metadata_path, "r", encoding="utf-8") as file:
            metadata = json.load(file)

        if not isinstance(metadata, dict):
            raise ValueError("Netinkamas metadata.json formatas.")

    
    old_identity = (
        metadata.get("dataset_id"),
        metadata.get("geometry_hash"),
        metadata.get("date"),
        metadata.get("product_signature"),
    )

    new_identity = (
        dataset_id,
        geometry_hash,
        date,
        product_signature,
    )

    identity_changed = old_identity != new_identity

    if metadata and identity_changed:

        # Neleidžiame pakeisti jau apdoroto arba
        # išvalyto rinkinio tapatybės.
        processed_dir = os.path.join(
            dataset_dir,
            "processed"
        )

        has_processed_files = (
            os.path.isdir(processed_dir)
            and any(
                os.path.isfile(
                    os.path.join(processed_dir, name)
                )
                for name in os.listdir(processed_dir)
            )
        )

        if (
            metadata.get("validated") is True
            or metadata.get("cleanup_complete") is True
            or has_processed_files
        ):
            raise RuntimeError(
                "Pasikeitė teritorija arba produktų rinkinys, "
                "tačiau kataloge jau yra apdorotų duomenų. "
                "Saugumo sumetimais operacija sustabdyta."
            )

    if identity_changed:
        metadata["validated"] = False
        metadata["cleanup_complete"] = False


    metadata.update({
        "dataset_id": dataset_id,
        "geometry_hash": geometry_hash,
        "date": date,
        "coverage": selected["coverage"],
        "cloud": selected["cloud"],
        "selected_products": len(product_ids),
        "product_ids": product_ids,
        "product_signature": product_signature,
        "territory_name": territory_name,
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




def set_validation_status(date, validated, data_dir=None):
    base_dir = (
        os.path.abspath(os.fspath(data_dir))
        if data_dir is not None
        else os.path.abspath(config.DOWNLOAD_BASE_DIR)
    )

    metadata_path = os.path.join(
        base_dir,
        date,
        "metadata.json"
    )

    if not os.path.isfile(metadata_path):
        print(f"Metaduomenų failas nerastas: {metadata_path}")
        return False

    try:
        with open(metadata_path, "r", encoding="utf-8") as file:
            metadata = json.load(file)

        if not isinstance(metadata, dict):
            raise ValueError("Netinkamas metaduomenų formatas.")

        if metadata.get("date") != date:
            raise ValueError("Metaduomenų data neatitinka rinkinio.")

        required_fields = (
            "dataset_id",
            "geometry_hash",
            "product_signature",
            "product_ids",
        )

        if validated:
            missing = [
                field for field in required_fields
                if not metadata.get(field)
            ]

            if missing:
                raise ValueError(
                    "Negalima patvirtinti rinkinio. "
                    "Trūksta metaduomenų: "
                    + ", ".join(missing)
                )

        metadata["validated"] = bool(validated)

        if not validated:
            metadata["cleanup_complete"] = False

        temp_path = metadata_path + ".tmp"

        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(
                metadata,
                file,
                indent=4,
                ensure_ascii=False
            )

        os.replace(temp_path, metadata_path)
        return True

    except Exception as error:
        print(f"Nepavyko išsaugoti validavimo būsenos: {error}")
        return False

def set_download_timestamp(dataset_dir):
    from datetime import datetime

    metadata_path = os.path.join(
        dataset_dir, "metadata.json"
    )

    with open(metadata_path, "r", encoding="utf-8") as file:
        metadata = json.load(file)

    metadata["downloaded_at"] = (
        datetime.now().astimezone().isoformat(
            timespec="seconds"
        )
    )

    temp_path = metadata_path + ".tmp"

    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(
            metadata,
            file,
            indent=4,
            ensure_ascii=False
        )

    os.replace(temp_path, metadata_path)