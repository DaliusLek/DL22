from aoi import load_aoi, get_bbox
from copernicus_search import search_products, CopernicusSearchError
from coverage import calculate_coverage
from clouds import prepare_geometry, calculate_cloud_percentage, CloudAuthenticationError
from auth import get_access_token, get_download_token
from download import (
    prepare_downloads,
    print_download_plan,
    confirm_download,
    download_products
)
from product_selection import (
    analyse_products,
    analyse_acquisitions,
    select_minimal_products,
    inspect_download_assets
)
# from config import (MIN_COVERAGE, MAX_CLOUD_OVER_LT, 
                    # AOI_FILE, DOWNLOAD_BASE_DIR, 
                    # STAC_URL, MAX_CLOUD, 
                    # START_DATE, END_DATE)
import config
from metadata import save_metadata
from local_data import get_downloaded_dates
from extract import extract_products
from qgis_runner import run_qgis_processing, run_qgis_validation
from excel_export import export_dates_to_excel
from cleanup import cleanup_menu
from settings_menu import show_settings_menu
from search_service import run_search
from download_service import (
    prepare_date_download,
    start_date_download,
    save_date_metadata
)



def show_search_progress(event, **details):

    if event == "loading_aoi":
        print("\nĮkeliama Lietuvos teritorija...")

    elif event == "searching_products":
        print("\nIeškoma Sentinel-2 produktų...")

    elif event == "products_found":
        print(f"Rasta produktų: {details['count']}")

    elif event == "calculating_coverage":
        print("\nSkaičiuojamas Lietuvos padengimas...")

    elif event == "coverage_calculated":
        print(
            f"Rasta {details['count']} datų "
            f"su bent {config.MIN_COVERAGE}% padengimu."
        )

    elif event == "authenticating":
        print("\nGaunamas Copernicus API tokenas...")

    elif event == "preparing_geometry":
        print("Paruošiama Lietuvos geometrija...")

    elif event == "checking_clouds":
        date = details["date"]
        index = details["index"]
        total = details["total"]

        if details["retry"] and index == 1:
            print("\nKARTOJAMOS NEPAVYKUSIOS DATOS")

        print(f"[{index}/{total}] {date}...")

    elif event == "clouds_calculated":
        print(
            f"  Debesuotumas: {details['cloud']:.2f}%"
        )

    elif event == "clouds_failed":
        print(
            f"  Nepavyko {details['date']}: "
            f"{details['error']}"
        )

    elif event == "search_complete":
        print(
            f"\nTinkamų datų: {details['count']} "
            f"(coverage >= {config.MIN_COVERAGE}% ir "
            f"cloud <= {config.MAX_CLOUD_OVER_LT}%)"
        )

        if details["failed_count"]:
            print(
                f"Nepavyko patikrinti datų: "
                f"{details['failed_count']}"
            )



def search_data():

    # geometry = load_aoi()
    # bbox = get_bbox(geometry)

    # print()
    # print("==============================================")
    # print("SENTINEL-2 DUOMENŲ PAIEŠKA")
    # print("==============================================")

    # print()
    # print("Ieškoma Sentinel-2 produktų...")

    # try:
    #     products = search_products(bbox)

    # except CopernicusSearchError as error:
    #     print()
    #     print("==============================================")
    #     print("COPERNICUS PAIEŠKOS KLAIDA")
    #     print("==============================================")
    #     print(f"Klaida: {error}")
    #     print()
    #     print("Patikrink interneto ryšį arba bandyk vėliau.")
    #     print("Grįžtama į pagrindinį meniu...")
    #     return

    # print(f"Rasta produktų: {len(products)}")

    # if not products:
    #     print()
    #     print("Pasirinktu laikotarpiu produktų nerasta.")
    #     return

    # print()
    # print("Skaičiuojamas Lietuvos padengimas...")

    # results = calculate_coverage(
    #     products,
    #     geometry
    # )

    # coverage_candidates = [
    #     result
    #     for result in results
    #     if result["coverage"] >= config.MIN_COVERAGE
    # ]

    # print(
    #     f"Rasta {len(coverage_candidates)} datų "
    #     f"su bent {config.MIN_COVERAGE}% padengimu."
    # )

    # if not coverage_candidates:
    #     print()
    #     print("Nerasta datų su pakankamu padengimu.")
    #     return

    # print()
    # print("Gaunamas Copernicus API tokenas...")

    # try:
    #     token = get_access_token()

    # except Exception as error:
    #     print()
    #     print("Nepavyko gauti Copernicus API tokeno.")
    #     print(f"Klaida: {error}")
    #     print()
    #     print("Patikrink prisijungimo duomenis arba bandyk vėliau.")
    #     return

    # print("Paruošiama Lietuvos geometrija...")

    # geometry_3035 = prepare_geometry(
    #     geometry
    # )

    # print()
    # print("Skaičiuojamas debesuotumas...")

    # final_results = []
    # failed_dates = []

    # for index, result in enumerate(
    #     coverage_candidates,
    #     start=1
    # ):

    #     date = result["date"]

    #     print(
    #         f"[{index}/{len(coverage_candidates)}] "
    #         f"{date}..."
    #     )

    #     try:

    #         cloud = calculate_cloud_percentage(
    #             date,
    #             geometry_3035,
    #             token
    #         )

    #         result["cloud"] = cloud

    #         print(
    #             f"  Debesuotumas: {cloud:.2f}%"
    #         )

    #         if cloud <= config.MAX_CLOUD_OVER_LT:
    #             final_results.append(result)

    #     except CloudAuthenticationError as error:
    #         print()
    #         print(f"Autentifikacijos klaida: {error}")
    #         print("Debesuotumo tikrinimas nutrauktas.")
    #         return

    #     except Exception as error:

    #         print(
    #             f"  Nepavyko {date}: "
    #             f"{error}"
    #         )

    #         failed_dates.append(result)

    # if failed_dates:

    #     print()
    #     print("==============================================")
    #     print("KARTOJAMOS NEPAVYKUSIOS DATOS")
    #     print("==============================================")

    #     print(
    #         f"Nepavyko iš pirmo karto: "
    #         f"{len(failed_dates)}"
    #     )

    #     still_failed = []

    #     for index, result in enumerate(
    #         failed_dates,
    #         start=1
    #     ):

    #         date = result["date"]

    #         print(
    #             f"[{index}/{len(failed_dates)}] "
    #             f"{date}..."
    #         )

    #         try:

    #             cloud = calculate_cloud_percentage(
    #                 date,
    #                 geometry_3035,
    #                 token
    #             )

    #             result["cloud"] = cloud

    #             print(
    #                 f"  Debesuotumas: {cloud:.2f}%"
    #             )

    #             if cloud <= config.MAX_CLOUD_OVER_LT:
    #                 final_results.append(result)

    #         except CloudAuthenticationError as error:
    #             print()
    #             print(f"Autentifikacijos klaida: {error}")
    #             print("Debesuotumo tikrinimas nutrauktas.")
    #             return

    #         except Exception as error:

    #             print(
    #                 f"  VIS DAR NEPAVYKO {date}: "
    #                 f"{error}"
    #             )

    #             still_failed.append(result)

    #     failed_dates = still_failed


    # print()
    # print(
    #     f"Tinkamų datų: {len(final_results)} "
    #     f"(coverage >= {config.MIN_COVERAGE}% ir "
    #     f"cloud <= {config.MAX_CLOUD_OVER_LT}%)"
    # )

    # if failed_dates:

    #     print()
    #     print(
    #         "Nepavyko gauti debesuotumo "
    #         "šioms datoms:"
    #     )

    #     for result in failed_dates:
    #         print(
    #             f"  - {result['date']}"
    #         )

    # if not final_results:

    #     print()

    #     if failed_dates:
    #         print(
    #             "Tinkamų datų nepatvirtinta. "
    #             "Kai kurių datų debesuotumo "
    #             "nepavyko patikrinti dėl klaidų."
    #         )
    #     else:
    #         print(
    #             "Nėra tinkamų datų pagal "
    #             "nustatytus kriterijus."
    #         )

    #     return


    
    print()
    print("==============================================")
    print("SENTINEL-2 DUOMENŲ PAIEŠKA")
    print("==============================================")

    try:
        search_result = run_search(
            progress=show_search_progress
        )

    except Exception as error:
        print()
        print("==============================================")
        print("PAIEŠKOS KLAIDA")
        print("==============================================")
        print(f"Klaida: {error}")
        print("Grįžtama į pagrindinį meniu...")
        return

    geometry = search_result["geometry"]
    products = search_result["products"]
    final_results = search_result["results"]
    failed_dates = search_result["failed_dates"]

    if not products:
        print("\nPasirinktu laikotarpiu produktų nerasta.")
        return

    if failed_dates:
        print()
        print("Nepavyko gauti debesuotumo šioms datoms:")

        for result in failed_dates:
            print(f"  - {result['date']}")

    if not final_results:
        print()

        if failed_dates:
            print(
                "Tinkamų datų nepatvirtinta. "
                "Kai kurių datų debesuotumo "
                "nepavyko patikrinti dėl klaidų."
            )
        else:
            print(
                "Nėra tinkamų datų pagal "
                "nustatytus kriterijus."
            )

        return


    print()
    print("Kaip rūšiuoti?")
    print("1 - Pagal datą")
    print("2 - Pagal debesuotumą")
    print("3 - Pagal padengiamumą")
    print()
    print("0 - Grįžti į pagrindinį meniu")

    choice = input(
        "Pasirinkimas: "
    ).strip()

    if choice == "1":

        final_results.sort(
            key=lambda x: x["date"]
        )

    elif choice == "2":

        final_results.sort(
            key=lambda x: x["cloud"]
        )

    elif choice == "3":

        final_results.sort(
            key=lambda x: x["coverage"],
            reverse=True
        )

    elif choice == "0":
        
        print()
        print(
            "Grįžtama į pagrindinį meniu..."
        )
        return

    else:

        print()
        print(
            "Neatpažintas pasirinkimas. "
            "Rūšiuojama pagal debesuotumą."
        )

        final_results.sort(
            key=lambda x: x["cloud"]
        )

    print()
    print("TINKAMOS DATOS")
    print(
        "----------------------------------------------------"
    )

    print(
        "DATE         COVERAGE     CLOUDS       PRODUCTS"
    )

    print(
        "----------------------------------------------------"
    )

    for result in final_results:

        print(
            f"{result['date']}   "
            f"{result['coverage']:6.2f}%      "
            f"{result['cloud']:6.2f}%      "
            f"{result['products']}"
        )

    print()
    print("PASIRINK DATĄ")
    print("-----------------------------------")
    print("0 - Grįžti į pagrindinį meniu")

    for index, result in enumerate(
        final_results,
        start=1
    ):

        print(
            f"{index} - {result['date']} "
            f"(coverage {result['coverage']:.2f}%, "
            f"clouds {result['cloud']:.2f}%)"
        )

    while True:

        choice = input(
            "\nDatos numeris: "
        )

        if choice == "0":
            print()
            print(
                "Grįžtama į pagrindinį meniu..."
            )
            return

        try:

            choice = int(choice)

            if 1 <= choice <= len(final_results):
                break

        except ValueError:
            pass

        print(
            "Neteisingas pasirinkimas."
        )

    selected = final_results[
        choice - 1
    ]

    selected_date = selected["date"]

    print()
    print("-----------------------------------")
    print(
        f"Pasirinkta data: "
        f"{selected_date}"
    )
    print(
        f"Padengimas: "
        f"{selected['coverage']:.2f}%"
    )
    print(
        f"Debesuotumas: "
        f"{selected['cloud']:.2f}%"
    )
    print("-----------------------------------")

    # analyse_products(
    #     products,
    #     selected_date,
    #     geometry
    # )

    # analyse_acquisitions(
    #     products,
    #     selected_date,
    #     geometry
    # )

    # selected_products = select_minimal_products(
    #     products,
    #     selected_date,
    #     geometry
    # )

    # save_metadata(
    #     selected,
    #     selected_products
    # )


    # downloads = prepare_downloads(
    #     selected_products
    # )

    # print_download_plan(
    #     downloads,
    #     selected_date
    # )

    # if confirm_download():

    #     print()
    #     print(
    #         "Gaunamas download tokenas..."
    #     )

    #     download_token = get_download_token()

    #     download_products(
    #         downloads,
    #         selected_date,
    #         download_token
    #     )

    # else:

    #     print()
    #     print(
    #         "Atsisiuntimas atšauktas."
    #     )

    # print()
    # print(
    #     "Grįžtama į pagrindinį meniu..."
    # )

    
    try:
        download_plan = prepare_date_download(
            products,
            selected,
            geometry,
        )

        print_download_plan(
            download_plan["downloads"],
            selected_date,
        )

    except Exception as error:
        print()
        print("Nepavyko paruošti atsisiuntimo.")
        print(f"Klaida: {error}")
        return

    if confirm_download():

        try:
            save_date_metadata(download_plan)

            print()
            print("Gaunamas download tokenas...")

            start_date_download(download_plan)

        except Exception as error:
            print()
            print("Atsisiuntimo metu įvyko klaida.")
            print(f"Klaida: {error}")

    else:
        print()
        print("Atsisiuntimas atšauktas.")

    print()
    print("Grįžtama į pagrindinį meniu...")



def show_downloaded_data():

    dates = get_downloaded_dates()

    print()
    print("==============================================")
    print("TURIMI DUOMENYS")
    print("==============================================")

    if not dates:

        print()
        print("Išsaugotų datų nėra.")
        return

    print()

    for item in dates:

        date = item["date"]

        coverage = item.get(
            "coverage",
            0
        )

        cloud = item.get(
            "cloud",
            0
        )

        selected = item.get(
            "selected_products",
            0
        )

        zip_count = item.get(
            "zip_count",
            0
        )

        safe_count = item.get(
            "safe_count",
            0
        )

        processed_count = item.get(
            "processed_count",
            0
        )

        print(
            "----------------------------------------------"
        )

        print(
            f"Data: {date}"
        )

        print(
            f"Padengimas: {coverage:.2f}%"
        )

        print(
            f"Debesuotumas: {cloud:.2f}%"
        )

        print(
            f"Pasirinkta produktų: {selected}"
        )

        if item["download_complete"]:

            print(
                f"Download: OK "
                f"({zip_count}/{selected})"
            )

        else:

            print(
                f"Download: NEBAIGTA "
                f"({zip_count}/{selected})"
            )

        if item["extract_complete"]:

            print(
                f"Išarchyvuota: OK "
                f"({safe_count}/{selected})"
            )

        else:

            print(
                f"Išarchyvuota: NEBAIGTA "
                f"({safe_count}/{selected})"
            )

        if item["process_complete"]:

            print(
                f"Rasteriai: OK "
                f"({processed_count}/16)"
            )

        else:

            print(
                f"Rasteriai: NEBAIGTA "
                f"({processed_count}/16)"
            )

        print(
            f"Rezultatų failai: "
            f"{processed_count}/16"
        )

        if item["validation_complete"]:

            print(
                "Validacija: OK"
            )

        else:

            print(
                "Validacija: NEATLIKTA / NEPRAĖJO"
            )

    print(
        "----------------------------------------------"
    )


def process_existing_data():

    print()
    print("==============================================")
    print("DUOMENŲ APDOROJIMAS")
    print("==============================================")

    dates = get_downloaded_dates()

    if not dates:

        print()
        print("Turimų duomenų nerasta.")
        return

    print()
    print("Pasirink datą:")
    print()

    for index, data in enumerate(
        dates,
        start=1
    ):

        print(
            f"{index} - {data['date']} "
            f"| coverage {data['coverage']:.2f}% "
            f"| clouds {data['cloud']:.2f}% "
            f"| ZIP {data['zip_count']} "
            f"| SAFE {data['safe_count']}"
        )

    print()
    print("0 - Grįžti")

    while True:

        choice = input(
            "\nDatos numeris: "
        ).strip()

        if choice == "0":
            return

        try:

            choice = int(choice)

            if 1 <= choice <= len(dates):
                break

        except ValueError:
            pass

        print("Neteisingas pasirinkimas.")

    selected = dates[
        choice - 1
    ]

    selected_date = selected[
        "date"
    ]

    process_date_menu(
        selected_date
    )

def full_processing(date):

    print()
    print("==============================================")
    print("PILNAS DUOMENŲ APDOROJIMAS")
    print("==============================================")
    print(f"Data: {date}")
    print()

    print()
    print("==============================================")
    print("1/3 - ZIP IŠARCHYVAVIMAS")
    print("==============================================")

    try:

        extract_products(date)

    except Exception as error:

        print()
        print("Išarchyvavimo metu įvyko klaida:")
        print(error)

        print()
        print("Pilnas apdorojimas nutrauktas.")

        return False

    print()
    print("==============================================")
    print("2/3 - RASTERIŲ APDOROJIMAS")
    print("==============================================")

    processing_success = run_qgis_processing(
        date
    )

    if not processing_success:

        print()
        print("Rasterių apdorojimas nepavyko.")
        print("Pilnas apdorojimas nutrauktas.")

        return False

    print()
    print("==============================================")
    print("3/3 - REZULTATŲ PATIKRA")
    print("==============================================")

    validation_success = run_qgis_validation(
        date
    )

    if not validation_success:

        print()
        print(
            "Rasteriai sukurti, tačiau dalis "
            "rezultatų nepraėjo patikros."
        )

        return False

    print()
    print("==============================================")
    print("PILNAS APDOROJIMAS BAIGTAS")
    print("==============================================")

    print(f"Data: {date}")
    print("Išarchyvavimas: OK")
    print("Rasterių apdorojimas: OK")
    print("Rezultatų patikra: OK")

    print()
    print(
        "Duomenys paruošti naudojimui."
    )

    cleanup_menu(date)

    return True

def process_date_menu(date):

    while True:

        print()
        print("==============================================")
        print(f"{date} APDOROJIMAS")
        print("==============================================")

        print("1 - Išarchyvuoti ZIP")
        print("2 - Apdoroti rasterius")
        print("3 - Patikrinti apdorojimo rezultatus")
        print("4 - Pilnas apdorojimas")
        print("0 - Grįžti")

        print()

        choice = input(
            "Pasirinkimas: "
        ).strip()

        if choice == "1":

            confirm = input(
                f"Išarchyvuoti {date} ZIP failus? (y/n): "
            ).strip().lower()

            if confirm in [
                "y",
                "yes",
                "t",
                "taip"
            ]:

                extract_products(
                    date
                )

            else:

                print(
                    "Išarchyvavimas atšauktas."
                )

        elif choice == "2":

            confirm = input(
                f"Paleisti {date} rasterių "
                f"apdorojimą? (y/n): "
            ).strip().lower()

            if confirm in [
                "y",
                "yes",
                "t",
                "taip"
            ]:

                run_qgis_processing(
                    date
                )

            else:

                print(
                    "Rasterių apdorojimas atšauktas."
                )

        elif choice == "3":

            run_qgis_validation(
                date
            )

        elif choice == "4":

            print()
            print(
                f"Bus atliktas pilnas {date} "
                f"duomenų apdorojimas:"
            )

            print()
            print("1. ZIP išarchyvavimas")
            print("2. Rasterių apdorojimas")
            print("3. Rezultatų patikra")

            print()

            confirm = input(
                "Pradėti? (y/n): "
            ).strip().lower()

            if confirm in [
                "y",
                "yes",
                "t",
                "taip"
            ]:

                full_processing(
                    date
                )

            else:

                print(
                    "Pilnas apdorojimas atšauktas."
                )

        elif choice == "0":

            return

        else:

            print(
                "Neteisingas pasirinkimas."
            )


def show_settings():

    print()
    print("==============================================")
    print("PROGRAMOS NUSTATYMAI")
    print("==============================================")

    print()
    print(f"Pradžios data: {config.START_DATE}")
    print(f"Pabaigos data: {config.END_DATE}")

    print()
    print(f"AOI failas:")
    print(f"  {config.AOI_FILE}")

    print()
    print(f"STAC debesuotumo riba: {config.MAX_CLOUD}%")
    print(f"Minimalus padengiamumas: {config.MIN_COVERAGE}%")
    print(f"Maksimalus debesuotumas: {config.MAX_CLOUD_OVER_LT}%")

    print()
    print("Duomenų saugojimo vieta:")
    print(f"  {config.DOWNLOAD_BASE_DIR}")

    print()
    input("Spausk ENTER grįžti...")


def print_menu():

    print()
    print("==============================================")
    print("          Meniu")
    print("==============================================")
    print()
    print("1 - Ieškoti Sentinel-2 duomenų")
    print("2 - Peržiūrėti turimus duomenis")
    print("3 - Apdoroti turimus duomenis")
    print("4 - Eksportuoti į Excel")
    print("5 - Nustatymai")
    print("0 - Išeiti")
    print()
    print("==============================================")


def main():

    while True:

        print_menu()

        choice = input(
            "Pasirinkimas: "
        ).strip()

        if choice == "1":

            search_data()

        elif choice == "2":

            show_downloaded_data()

        elif choice == "3":

            process_existing_data()

        elif choice == "4":

            export_dates_to_excel()

        elif choice == "5":

            show_settings_menu()
            config.reload_config()

        elif choice == "0":

            print()
            print("Programa baigta.")
            break

        else:

            print()
            print(
                "Neteisingas pasirinkimas."
            )


if __name__ == "__main__":
    main()