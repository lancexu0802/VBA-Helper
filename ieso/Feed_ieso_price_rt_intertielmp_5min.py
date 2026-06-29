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

log = logbook.Logger("Feed_ieso_price_rt_intertielmp_5min")

# return value
jw_data = {}

class Feed_ieso_price_rt_intertielmp_5min(FI.Feed_IESO):
    def __init__(self):
        """
        Initialize the Feed_ieso_price_rt_intertielmp_5min class with specific configurations.
        """
        name = "Feed_ieso_price_rt_intertielmp_5min"
        base_url = C.get_config("ieso_price_rt_intertielmp_5min")
        file_name_format = "PUB_RealTimeIntertieLMP{}.xml"
        super().__init__(name, base_url, file_name_format)

        # Set the table_name attribute
        self.table_name = "ieso_price_rt_intertielmp_5min"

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

        log.info("Parsing XML content for IESO Price RT Intertie LMP 5min")
        soup = BeautifulSoup(content, features="xml")
        ddate_str = soup.find("DeliveryDate").text
        delivery_hour_str = soup.find("DeliveryHour").text

        # Prepare the data dictionary
        data = {
            "ddate": [],
            "hour": [],
            "dinterval": [],
            "intertie_pricing_loc": [],
            "intertie_lmp": [],
            "energy_loss_price": [],
            "energy_congestion_price": [],
            "external_congestion_price": [],
            "nisl_price": [],
            "flag": [],
        }

        component_column_mappings = {
            "Intertie LMP": "intertie_lmp",
            "Energy Loss Price": "energy_loss_price",
            "Energy Congestion Price": "energy_congestion_price",
            "External Congestion Price": "external_congestion_price",
            "Net Interchange Scheduling Limit (NISL) Price": "nisl_price",
        }

        intertie_lm_prices = soup.find_all("IntertieLMPrice")

        for intertie_lm_price in intertie_lm_prices:
            intertie_pl_name = intertie_lm_price.find("IntertiePLName").text
            components = intertie_lm_price.find_all("Components")
            flags = [""] * 12

            for component in components:
                interval_lmps = component.find_all("IntervalLMP")
                lmp_component = component.find("LMPComponent").text
                target_column = component_column_mappings[lmp_component]

                for i, interval_lmp in enumerate(interval_lmps):
                    lmp = interval_lmp.find("LMP").text
                    data[target_column].append(None if lmp == '' else lmp)
                    flag = interval_lmp.find("Flag").text

                    if flags[i] == "":
                        flags[i] = flag

                    if flag not in ("DSO-RD", ""):
                        flags[i] = flag

            data["ddate"].extend([ddate_str] * 12)
            data["hour"].extend([delivery_hour_str] * 12)
            data["dinterval"].extend(list(range(1, 13)))
            data["intertie_pricing_loc"].extend([intertie_pl_name] * 12)
            data["flag"].extend(flags)

        # Convert the dictionary to a DataFrame
        df = pd.DataFrame(data)

        # Drop rows where intertie_lmp is None or null
        df = df[df["intertie_lmp"].notnull()]

        ddate = datetime.strptime(ddate_str, "%Y-%m-%d")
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

        # Update ieso_price_rt_intertielmp_hourly table
        log.info("Updating ieso_price_rt_intertielmp_hourly table")
        engine = C.get_db_engine("mkt")
        with engine.connect() as connection:
            sql = f"""
            REPLACE INTO ieso_price_rt_intertielmp_hourly (
                ddate,
                hour,
                intertie_pricing_loc,
                lmp,
                loss,
                cong,
                icp,
                nisl
            )
            SELECT 
                ddate,
                hour,
                intertie_pricing_loc,
                AVG(intertie_lmp) AS lmp,
                AVG(energy_loss_price) AS loss,
                AVG(energy_congestion_price) AS cong,
                AVG(external_congestion_price) AS icp,
                AVG(nisl_price) AS nisl
            FROM ieso_price_rt_intertielmp_5min
            WHERE ddate = '{ddate_str}' AND hour = '{delivery_hour_str}'
            GROUP BY ddate, hour, intertie_pricing_loc
            ORDER BY ddate, hour;
            """
            connection.execute(sql)

        jw_data.update({
            "data_type": "json",
            "data": df.head(10).to_json(orient="records"),
        })


def main(argv):
    log.info("argv : \n{}".format(argv))

    custom_url = "https://reports-public.ieso.ca/public/RealTimeIntertieLMP/PUB_RealTimeIntertieLMP_2026062421.xml"

    log.info("Downloading custom XML from: {}".format(custom_url))

    response = requests.get(custom_url, timeout=60)
    response.raise_for_status()

    file_name = custom_url.split("/")[-1]
    local_file_path = os.path.join(tempfile.gettempdir(), file_name)

    with open(local_file_path, "wb") as fp:
        fp.write(response.content)

    log.info("Custom XML saved to: {}".format(local_file_path))

    fb = Feed_ieso_price_rt_intertielmp_5min()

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
