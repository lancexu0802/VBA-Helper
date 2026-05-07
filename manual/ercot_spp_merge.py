import os
import pandas as pd


UNZIP_DIR = "unzipped"
OUTPUT_FILE = "ercot_spp_node_hub_20260501.xlsx"


def find_csv_files(folder):
    csv_files = []

    for root, dirs, files in os.walk(folder):
        for file in files:
            if file.lower().endswith(".csv"):
                csv_files.append(os.path.join(root, file))

    return csv_files


def read_all_csv_to_excel():
    csv_files = find_csv_files(UNZIP_DIR)

    print(f"Found {len(csv_files)} csv files")

    all_dfs = []

    for csv_path in csv_files:
        print(f"Reading: {csv_path}")

        file_name = os.path.basename(csv_path)

        df = pd.read_csv(
            csv_path,
            sep=";",
            dtype=str,
            engine="python"
        )

        # 加来源文件名，方便 debug
        df["source_file"] = file_name

        all_dfs.append(df)

    if len(all_dfs) == 0:
        print("No csv files found.")
        return

    final_df = pd.concat(all_dfs, ignore_index=True)

    final_df.to_excel(OUTPUT_FILE, index=False)

    print(f"Done. Excel saved: {OUTPUT_FILE}")
    print(f"Total rows: {len(final_df)}")


if __name__ == "__main__":
    read_all_csv_to_excel()
