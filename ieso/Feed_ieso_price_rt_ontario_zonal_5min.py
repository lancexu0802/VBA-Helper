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

log = logbook.Logger("Feed_ieso_price_rt_ontario_zonal_5min")

# return value
jw_data = {}

class Feed_ieso_price_rt_ontario_zonal_5min(FI.Feed_IESO):
    def __init__(self):
        """
        Initialize the Feed_ieso_price_rt_ontario_zonal_5min class with specific configurations.
        """
        name = "Feed_ieso_price_rt_ontario_zonal_5min"
        base_url = C.get_config("ieso_price_rt_ontario_zonal_5min")
        file_name_format = "PUB_RealtimeOntarioZonalPrice{}.xml"
        super().__init__(name, base_url, file_name_format)

        # Set the table_name attribute
        self.table_name = "ieso_price_rt_ontario_zonal_5min"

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

        log.info("Parsing XML content for IESO Price RT Ontario Zonal 5min")
        soup = BeautifulSoup(content, features="xml")

        # DeliveryDate (required)
        delivery_date_tag = soup.find("DeliveryDate")
        if delivery_date_tag is None:
            log.error("DeliveryDate tag not found")
            raise ValueError("DeliveryDate tag not found")

        delivery_date_text = delivery_date_tag.text
        if delivery_date_text is None:
            log.error("DeliveryDate text is None")
            raise ValueError("DeliveryDate text is None")

        delivery_date_text = delivery_date_text.strip()
        if delivery_date_text == "":
            log.error("DeliveryDate is empty")
            raise ValueError("DeliveryDate is empty")

        ddate = datetime.strptime(delivery_date_text, "%Y-%m-%d").date()

        # DeliveryHour (required)
        delivery_hour_tag = soup.find("DeliveryHour")
        if delivery_hour_tag is None:
            log.error("DeliveryHour tag not found")
            raise ValueError("DeliveryHour tag not found")

        delivery_hour_text = delivery_hour_tag.text
        if delivery_hour_text is None:
            log.error("DeliveryHour text is None")
            raise ValueError("DeliveryHour text is None")

        delivery_hour_text = delivery_hour_text.strip()
        if delivery_hour_text == "":
            log.error("DeliveryHour is empty")
            raise ValueError("DeliveryHour is empty")

        hour = int(delivery_hour_text)

        # Prepare the data dictionary
        data = {
            "ddate": [],
            "hour": [],
            "dinterval": [],
            "zonal_price": [],
            "energy_loss_price": [],
            "energy_congestion_price": [],
            "flag": [],
        }

        # Parse repeated <ZonalPrice> blocks
        zonal_price_tags = soup.find_all("ZonalPrice")
        if zonal_price_tags is None:
            zonal_price_tags = []

        if len(zonal_price_tags) == 0:
            log.error("No ZonalPrice tags found")
            raise ValueError("No ZonalPrice tags found")

        interval_seen = set()

        for zp in zonal_price_tags:

            # Interval
            interval_tag = zp.find("Interval")
            if interval_tag is None:
                continue

            interval_text = interval_tag.text
            if interval_text is None:
                continue

            interval_text = interval_text.strip()
            if interval_text == "":
                continue

            dinterval = int(interval_text)

            # De-dup intervals to avoid PK conflicts
            if dinterval in interval_seen:
                continue

            interval_seen.add(dinterval)

            # Flag
            flag_tag = zp.find("Flag")
            if flag_tag is None:
                flag = None
            else:
                flag_text = flag_tag.text
                if flag_text is None:
                    flag = None
                else:
                    flag_text = flag_text.strip()
                    if flag_text == "":
                        flag = None
                    else:
                        flag = flag_text

            # LmpCap
            lmp_tag = zp.find("LmpCap")
            if lmp_tag is None:
                zonal_price = None
            else:
                lmp_text = lmp_tag.text
                if lmp_text is None:
                    zonal_price = None
                else:
                    lmp_text = lmp_text.strip()
                    if lmp_text == "":
                        zonal_price = None
                    else:
                        try:
                            zonal_price = float(lmp_text)
                        except Exception:
                            log.error(f"Invalid LmpCap value: {lmp_text}")
                            zonal_price = None

            # LossPriceCap
            loss_tag = zp.find("LossPriceCap")
            if loss_tag is None:
                energy_loss_price = None
            else:
                loss_text = loss_tag.text
                if loss_text is None:
                    energy_loss_price = None
                else:
                    loss_text = loss_text.strip()
                    if loss_text == "":
                        energy_loss_price = None
                    else:
                        try:
                            energy_loss_price = float(loss_text)
                        except Exception:
                            log.error(f"Invalid LossPriceCap value: {loss_text}")
                            energy_loss_price = None

            # CongPriceCap
            cong_tag = zp.find("CongPriceCap")
            if cong_tag is None:
                energy_congestion_price = None
            else:
                cong_text = cong_tag.text
                if cong_text is None:
                    energy_congestion_price = None
                else:
                    cong_text = cong_text.strip()
                    if cong_text == "":
                        energy_congestion_price = None
                    else:
                        try:
                            energy_congestion_price = float(cong_text)
                        except Exception:
                            log.error(f"Invalid CongPriceCap value: {cong_text}")
                            energy_congestion_price = None

            data["ddate"].append(ddate)
            data["hour"].append(hour)
            data["dinterval"].append(dinterval)
            data["zonal_price"].append(zonal_price)
            data["energy_loss_price"].append(energy_loss_price)
            data["energy_congestion_price"].append(energy_congestion_price)
            data["flag"].append(flag)

        # Convert the dictionary to a DataFrame
        df = pd.DataFrame(data)

        # Keep rows where zonal_price is not null
        df = df[df["zonal_price"].notnull()]

        if not df.empty:
            df = df.sort_values(["ddate", "hour", "dinterval"])

        if df.empty:
            zonal_price_average = 0.0
            energy_loss_price_average = 0.0
            energy_congestion_price_average = 0.0
        else:
            zonal_price_average = df["zonal_price"].mean()
            energy_loss_price_average = df["energy_loss_price"].mean()
            energy_congestion_price_average = df["energy_congestion_price"].mean()

            if zonal_price_average is None:
                zonal_price_average = 0.0

            if energy_loss_price_average is None:
                energy_loss_price_average = 0.0

            if energy_congestion_price_average is None:
                energy_congestion_price_average = 0.0

        # Set the archived file basename if not already set
        if not self.archived_file_basename:
            self.archived_file_basename = f"{self.stem}_{ddate.strftime('%Y%m%d')}_{hour}.xml"

        if self.feed_date is None:
            self.feed_date = ddate

        log.info("Archiving files")
        if self.archive_file() is None:
            log.error("two feed files identical, failed in this run.")
            raise RuntimeError("two feed files identical, failed in this run.")

        # Load the parsed data into the database
        log.info(f"Loading data into table: {self.table_name}")
        self.load_to_database(df, self.table_name)
        
        # Update ieso_price_rt_ontario_zonal_hourly table
        log.info("Updating ieso_price_rt_ontario_zonal_hourly table")
        engine = C.get_db_engine("mkt")
        with engine.connect() as connection:
            sql = f"""
            REPLACE INTO ieso_price_rt_ontario_zonal_hourly (
                ddate,
                hour,
                zonal_price,
                energy_loss_price,
                energy_congestion_price
            )
            VALUES (
                '{ddate.strftime("%Y-%m-%d")}',
                {hour},
                {zonal_price_average},
                {energy_loss_price_average},
                {energy_congestion_price_average}
            );
            """
            connection.execute(sql)

        jw_data.update({
            "data_type": "json",
            "data": df.head(10).to_json(orient="records"),
        })


def main(argv):
    log.info("argv : \n{}".format(argv))

    custom_url = "https://reports-public.ieso.ca/public/RealtimeOntarioZonalPrice/PUB_RealtimeOntarioZonalPrice_2026062507.xml"

    log.info("Downloading custom XML from: {}".format(custom_url))

    response = requests.get(custom_url, timeout=60)
    response.raise_for_status()

    file_name = custom_url.split("/")[-1]
    local_file_path = os.path.join(tempfile.gettempdir(), file_name)

    with open(local_file_path, "wb") as fp:
        fp.write(response.content)

    log.info("Custom XML saved to: {}".format(local_file_path))

    fb = Feed_ieso_price_rt_ontario_zonal_5min()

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
