import pandas as pd
from bs4 import BeautifulSoup
from datetime import datetime
import logbook
import sys
import os
import tempfile
import requests

from configs import config as C
from etl.mkt_data_process.ieso import Feed_IESO as FI

log = logbook.Logger("Feed_ieso_rt_totals_5min")

# return value
jw_data = {}

class Feed_ieso_rt_totals_5min(FI.Feed_IESO):
    def __init__(self):
        """
        Initialize the Feed_ieso_rt_totals_5min class with specific configurations.
        """
        name = "Feed_ieso_rt_totals_5min"
        base_url = C.get_config("ieso_rt_totals_5min")
        file_name_format = "PUB_RealtimeTotals{}.xml"
        super().__init__(name, base_url, file_name_format)

        # Set the table_name attribute
        self.table_name = "ieso_rt_totals_5min"

    def load(self):
        """
        Read the downloaded file, parse the XML content, process the data, and load it into the database.
        """
        if not self.input_file:
            log.error("Input file is not set. Ensure the file is downloaded first.")
            raise ValueError("Input file is not set.")

        log.info(f"Reading input file: {self.input_file}")
        with open(self.input_file, "r", encoding="utf-8") as fp:
            content = fp.read()

        log.info("Parsing XML content for IESO RT Totals 5min")
        soup = BeautifulSoup(content, features="xml")
        ddate_str = soup.find("DeliveryDate").text
        deliver_hour = soup.find("DeliveryHour").text
        interval_energies = soup.find_all("IntervalEnergy")

        # Prepare the data dictionary
        data = {
            "ddate": [],
            "hour": [],
            "dinterval": [],
            "total_energy": [],
            "total_loss": [],
            "total_load": [],
            "total_disp_load_schedoff": [],
            "total_10s": [],
            "total_10n": [],
            "total_30r": [],
            "ontario_demand": [],
            "flag": [],
        }

        mapping = {
            "Total Energy": "total_energy",
            "Total Loss": "total_loss",
            "Total Load": "total_load",
            "Total Dispatch Load Scheduled OFF": "total_disp_load_schedoff",
            "Total 10S": "total_10s",
            "Total 10N": "total_10n",
            "Total 30R": "total_30r",
            "ONTARIO DEMAND": "ontario_demand",
            "Flag": "flag",
        }

        for interval_energy in interval_energies:
            dinterval = interval_energy.find("Interval").text
            data[mapping["Flag"]].append(interval_energy.find("Flag").text)
            data["dinterval"].append(dinterval)
            data["hour"].append(deliver_hour)
            data["ddate"].append(ddate_str)

            for mq in interval_energy.find_all("MQ"):
                market_quantity = mq.find("MarketQuantity")
                if market_quantity is not None:
                    energy_mw = mq.find("EnergyMW")
                    data[mapping[market_quantity.text]].append(energy_mw.text)

        # Convert the dictionary to a DataFrame
        df = pd.DataFrame(data)

        ddate = pd.Timestamp(ddate_str)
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

        jw_data.update({
            "data_type": "json",
            "data": df.head(10).to_json(orient="records"),
        })

        log.info("Data successfully loaded into the database.")


def main(argv):
    log.info("argv : \n{}".format(argv))

    custom_url = "https://reports-public.ieso.ca/public/RealtimeTotals/PUB_RealtimeTotals_2026062507.xml"

    log.info("Downloading custom XML from: {}".format(custom_url))

    response = requests.get(custom_url, timeout=60)
    response.raise_for_status()

    file_name = custom_url.split("/")[-1]
    local_file_path = os.path.join(tempfile.gettempdir(), file_name)

    with open(local_file_path, "wb") as fp:
        fp.write(response.content)

    log.info("Custom XML saved to: {}".format(local_file_path))

    fb = Feed_ieso_rt_totals_5min()

    # Tell load() to read this downloaded XML file
    fb.input_file = local_file_path

    # Optional: keep archive name same as original IESO file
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
