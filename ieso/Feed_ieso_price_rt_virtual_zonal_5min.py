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

log = logbook.Logger("Feed_ieso_price_rt_virtual_zonal_5min")

# return value
jw_data = {}

class Feed_ieso_price_rt_virtual_zonal_5min(FI.Feed_IESO):
    def __init__(self):
        """
        Initialize the Feed_ieso_price_rt_virtual_zonal_5min class with specific configurations.
        """
        name = "Feed_ieso_price_rt_virtual_zonal_5min"
        base_url = C.get_config("ieso_price_rt_virtual_zonal_5min")
        file_name_format = "PUB_RealtimeZonalEnergyPrices{}.xml"
        super().__init__(name, base_url, file_name_format)

        # Set the table_name attribute
        self.table_name = "ieso_price_rt_virtual_zonal_5min"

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

        log.info("Parsing XML content for IESO Price RT Virtual Zonal 5min")
        soup = BeautifulSoup(content, features="xml")

        # Extract delivery date and hour
        date_str = soup.find("DELIVERYDATE").text
        ddate = datetime.strptime(date_str, "%Y-%m-%d")
        hour_str = soup.find("DELIVERYHOUR").text

        # Prepare the data dictionary
        data = {
            "ddate": [],
            "hour": [],
            "dinterval": [],
            "zone": [],
            "zonal_price": [],
            "energy_loss_price": [],
            "energy_congestion_price": [],
            "flagno": [],
        }

        # Extract transaction zones and interval prices
        transaction_zones = soup.find_all("TransactionZone")
        for transaction_zone in transaction_zones:
            zone_name = transaction_zone.find("ZoneName").text

            interval_prices = transaction_zone.find_all("IntervalPrice")

            flagnos = [""] * 12
            for interval_price_elem in interval_prices:
                interval = interval_price_elem.find("Interval").text
                zonal_price = interval_price_elem.find("ZonalPrice").text.strip()
                energy_loss_price = interval_price_elem.find("EnergyLossPrice").text.strip()
                energy_cong_price = interval_price_elem.find("EnergyCongPrice").text.strip()
                flagno = interval_price_elem.find("FlagNo").text

                flag_idx = int(interval) - 1
                if flagnos[flag_idx] == "":
                    flagnos[flag_idx] = flagno

                if flagno not in ("", "0"):
                    flagnos[flag_idx] = flagno

                data["ddate"].append(date_str)
                data["hour"].append(hour_str)
                data["dinterval"].append(interval)
                data["zone"].append(zone_name)
                data["zonal_price"].append(zonal_price if zonal_price != '' else None)
                data["energy_loss_price"].append(energy_loss_price if energy_loss_price != '' else None)
                data["energy_congestion_price"].append(energy_cong_price if energy_cong_price != '' else None)

            data["flagno"].extend(flagnos)

        # Convert the dictionary to a DataFrame
        df = pd.DataFrame(data)

        # Keep rows where zonal_price is not null
        df = df[df["zonal_price"].notnull()]

        # Set the archived file basename if not already set
        if not self.archived_file_basename:
            self.archived_file_basename = f"{self.stem}_{ddate.strftime('%Y%m%d')}_{hour_str}.xml"
        if self.feed_date is None:
            self.feed_date = ddate

        log.info("Archiving files")
        if self.archive_file() is None:
            log.error("two feed files identical, failed in this run.")
            raise RuntimeError("two feed files identical, failed in this run.")

        # Load the parsed data into the database
        log.info(f"Loading data into table: {self.table_name}")
        self.load_to_database(df, self.table_name)

        # Update ieso_price_rt_virtual_zonal_hourly table
        log.info("Updating ieso_price_rt_virtual_zonal_hourly table")
        engine = C.get_db_engine("mkt")
        with engine.connect() as connection:
            sql = f"""
            REPLACE INTO ieso_price_rt_virtual_zonal_hourly (
                ddate,
                hour,
                zone,
                zonal_price,
                loss,
                cong
            )
            SELECT 
                ddate,
                hour,
                zone,
                AVG(zonal_price) AS zonal_price,
                AVG(energy_loss_price) AS loss,
                AVG(energy_congestion_price) AS cong
            FROM ieso_price_rt_virtual_zonal_5min
            WHERE ddate = '{date_str}' AND hour = '{hour_str}'
            GROUP BY ddate, hour, zone
            ORDER BY ddate, hour;
            """
            connection.execute(sql)

        jw_data.update({
            "data_type": "json",
            "data": df.head(10).to_json(orient="records"),
        })


def main(argv):
    log.info("argv : \n{}".format(argv))

    custom_url = "https://reports-public.ieso.ca/public/RealtimeZonalEnergyPrices/PUB_RealtimeZonalEnergyPrices_2026062507.xml"

    log.info("Downloading custom XML from: {}".format(custom_url))

    response = requests.get(custom_url, timeout=60)
    response.raise_for_status()

    file_name = custom_url.split("/")[-1]
    local_file_path = os.path.join(tempfile.gettempdir(), file_name)

    with open(local_file_path, "wb") as fp:
        fp.write(response.content)

    log.info("Custom XML saved to: {}".format(local_file_path))

    fb = Feed_ieso_price_rt_virtual_zonal_5min()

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
