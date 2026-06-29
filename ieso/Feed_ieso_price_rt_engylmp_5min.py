import pandas as pd
import io
import logbook
import sys
import os
import tempfile
import requests

from configs import config as C
from etl.mkt_data_process.ieso import Feed_IESO as FI

log = logbook.Logger("Feed_ieso_price_rt_engylmp_5min")

# return value
jw_data = {}

class Feed_ieso_price_rt_engylmp_5min(FI.Feed_IESO):
    def __init__(self):
        """
        Initialize the Feed_ieso_price_rt_engylmp_5min class with specific configurations.
        """
        name = "Feed_ieso_price_rt_engylmp_5min"
        base_url = C.get_config("ieso_price_rt_engylmp_5min")
        file_name_format = "PUB_RealtimeEnergyLMP{}.csv"
        super().__init__(name, base_url, file_name_format)

        # Set the table_name attribute
        self.table_name = "ieso_price_rt_engylmp_5min"

    def load(self):
        """
        Read the downloaded file, parse the CSV content, process the data, and load it into the database.
        """
        if not self.input_file:
            log.error("Input file is not set. Ensure the file is downloaded first.")
            raise ValueError("Input file is not set.")

        log.info(f"Reading input file: {self.input_file}")
        with open(self.input_file, "r", encoding="utf-8") as fp:
            content = fp.read()

        log.info("Parsing CSV content for IESO Price RT Energy LMP 5min")
        string_io = io.StringIO(content)

        # Extract the date from the first line
        first_line = string_io.readline()
        ddate = pd.Timestamp(first_line.split()[-1])  # The last value is the date from the source file

        # Define column names and read the CSV content
        column_names = ['Delivery Hour', 'Interval', 'Pricing Location', 'LMP', 'Energy Loss Price', 'Energy Congestion Price']
        df = pd.read_csv(string_io, skiprows=1, names=column_names)

        # Rename columns for clarity
        df.rename(
            columns={
                "Delivery Hour": "hour",
                "Interval": "dinterval",
                "Pricing Location": "pricing_loc",
                "LMP": "lmp",
                "Energy Loss Price": "energy_loss_price",
                "Energy Congestion Price": "energy_congestion_price",
            },
            inplace=True,
        )

        # Add the delivery date column
        df["ddate"] = ddate

        # Set the archived file basename if not already set
        if not self.archived_file_basename:
            arc_file_name = self.file_name_format.format("_{}{:02d}".format(ddate.strftime("%Y%m%d"), int(df.iloc[0]['hour'])))
            self.archived_file_basename = arc_file_name
        if self.feed_date is None:
            self.feed_date = ddate

        log.info("Archiving files")
        if self.archive_file() is None:
            log.error("two feed files identical, failed in this run.")
            raise RuntimeError("two feed files identical, failed in this run.")

        # Load the parsed data into the database
        log.info(f"Loading data into table: {self.table_name}")
        self.load_to_database(df, self.table_name)
        log.info("Data successfully loaded into the database.")

        jw_data.update({
            "data_type": "json",
            "data": df.head(10).to_json(orient="records"),
        })


def main(argv):
    log.info("argv : \n{}".format(argv))

    custom_url = "https://reports-public.ieso.ca/public/RealtimeEnergyLMP/PUB_RealtimeEnergyLMP_2026062507.csv"

    log.info("Downloading custom CSV from: {}".format(custom_url))

    response = requests.get(custom_url, timeout=60)
    response.raise_for_status()

    file_name = custom_url.split("/")[-1]
    local_file_path = os.path.join(tempfile.gettempdir(), file_name)

    with open(local_file_path, "wb") as fp:
        fp.write(response.content)

    log.info("Custom CSV saved to: {}".format(local_file_path))

    fb = Feed_ieso_price_rt_engylmp_5min()

    # Tell load() to read this downloaded CSV file
    fb.input_file = local_file_path

    # Keep archive name same as original IESO file
    fb.archived_file_basename = file_name

    # Directly parse + load database
    fb.load()

    log.info("fb: \n{}".format(fb))
    log.info("done")
    return jw_data


if __name__ == "__main__":
    C.init_logging(name=__file__)
    argv = sys.argv[1:]
    main(argv)
