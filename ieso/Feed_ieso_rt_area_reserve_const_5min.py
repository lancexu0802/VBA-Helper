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

log = logbook.Logger("Feed_ieso_rt_area_reserve_const_5min")

jw_data = {}

class Feed_ieso_rt_area_reserve_const_5min(FI.Feed_IESO):
    def __init__(self):
        name = "Feed_ieso_rt_area_reserve_const_5min"
        base_url = C.get_config("ieso_rt_area_reserve_const_5min")
        file_name_format = "PUB_RealtimeAreaReserveConst{}.xml"
        super().__init__(name, base_url, file_name_format)
        self.table_name = "ieso_rt_area_reserve_const_5min"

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

        log.info("Parsing XML content for Realtime Area Reserve Constraints Report")
        soup = BeautifulSoup(content, features="xml")
        ddate_str = soup.find("DeliveryDate").text
        delivery_hour = int(soup.find("DeliveryHour").text)

        # Build combined min/max rows during parsing
        combined = {}

        for regional_area_energies in soup.find_all("RegionalAreaEnergies"):
            region = regional_area_energies.find("RegionalArea").text
            for interval_energies in regional_area_energies.find_all("IntervalEnergies"):
                price_type = interval_energies.find("PriceType").text
                for interval_energy in interval_energies.find_all("IntervalEnergy"):
                    dinterval = int(interval_energy.find("Interval").text)
                    energy_mw = float(interval_energy.find("EnergyMW").text)
                    flag = interval_energy.find("Flag").text

                    key = (ddate_str, delivery_hour, dinterval, region)
                    if key not in combined:
                        combined[key] = {"min": None, "max": None, "flags": []}
                    if price_type == "Area Min. Reserve Req":
                        combined[key]["min"] = energy_mw
                        combined[key]["flags"].append(flag)
                    elif price_type == "Area Max. Reserve Req":
                        combined[key]["max"] = energy_mw
                        combined[key]["flags"].append(flag)

        # Process flags according to your rule
        def resolve_flag(flags):
            flags = [f for f in flags if f is not None]
            if len(flags) == 2 and flags[0] == "DSO-RD" and flags[1] == "DSO-RD":
                return "DSO-RD"
            for f in flags:
                if f != "DSO-RD":
                    return f
            return flags[0] if flags else None

        # Convert to DataFrame
        df = pd.DataFrame([
            {
                "ddate": k[0],
                "hour": k[1],
                "dinterval": k[2],
                "region": k[3],
                "min": v["min"],
                "max": v["max"],
                "flag": resolve_flag(v["flags"]),
            }
            for k, v in combined.items()
        ])

        ddate = datetime.strptime(ddate_str, "%Y-%m-%d")
        if not self.archived_file_basename:
            arc_file_name = self.file_name_format.format(ddate.strftime("_%Y%m%d"))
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

    custom_url = "https://reports-public.ieso.ca/public/RealtimeAreaReserveConst/PUB_RealtimeAreaReserveConst_2026062507.xml"

    log.info("Downloading custom XML from: {}".format(custom_url))

    response = requests.get(custom_url, timeout=60)
    response.raise_for_status()

    file_name = custom_url.split("/")[-1]
    local_file_path = os.path.join(tempfile.gettempdir(), file_name)

    with open(local_file_path, "wb") as fp:
        fp.write(response.content)

    log.info("Custom XML saved to: {}".format(local_file_path))

    fb = Feed_ieso_rt_area_reserve_const_5min()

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
