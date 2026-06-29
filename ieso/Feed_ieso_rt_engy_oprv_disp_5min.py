from datetime import datetime
from bs4 import BeautifulSoup
import pandas as pd
import logbook
import sys
import os
import tempfile
import requests

from configs import config as C
from etl.mkt_data_process.ieso import Feed_IESO as FI

log = logbook.Logger("Feed_ieso_rt_engy_oprv_disp_5min")

# return value
jw_data = {}

class Feed_ieso_rt_engy_oprv_disp_5min(FI.Feed_IESO):
    def __init__(self):
        """
        Initialize the Feed_ieso_rt_engy_oprv_disp_5min class with specific configurations.
        """
        name = "Feed_ieso_rt_engy_oprv_disp_5min"
        base_url = C.get_config("ieso_rt_engy_oprv_disp_5min")
        file_name_format = "CNF-NEXUS_ENGYOPRVRealtimeDispatch{}.xml"
        (username, password) = C.get_config("ieso_acct").split(":")
        super().__init__(name, base_url, file_name_format, username, password)

        # Set the table_name attribute
        self.table_name = "ieso_rt_engy_oprv_disp_5min"

    def load(self):
        """
        Read the downloaded file, parse the text content, process the data, and load it into the database.
        """
        if not self.input_file:
            log.error("Input file is not set. Ensure the file is downloaded first.")
            raise ValueError("Input file is not set.")

        log.info(f"Reading input file: {self.input_file}")
        with open(self.input_file, "r", encoding="utf-8") as fp:
            content = fp.read()

        log.info("Parsing XML content")
        soup = BeautifulSoup(content, features="xml")
        ddate_str = soup.find("DeliveryDate").text
        hour_str = soup.find("DeliveryHour").text
        
        # Parse all Resource blocks
        resources = soup.find_all("Resource")

        rows = []
        for res in resources:
            tie_point_id = res.find("TiePointID").text if res.find("TiePointID") else None
            resource_name = res.find("ResourceName").text if res.find("ResourceName") else None
            resource_type = res.find("ResourceType").text if res.find("ResourceType") else None
            nerc_tag_id = res.find("NercTagID").text if res.find("NercTagID") else None

            schedule_energies = res.find_all("ScheduleEnergies")
            for sch_energy in schedule_energies:
                price_type = sch_energy.find("PriceType").text if sch_energy.find("PriceType") else None
                schedule_energy = sch_energy.find_all("ScheduleEnergy")
                for se in schedule_energy:
                    interval_energies = se.find_all("IntervalEnergy")
                    for ie in interval_energies:
                        interval = ie.find("Interval").text if ie.find("Interval") else None
                        energy_mw = ie.find("EnergyMW").text if ie.find("EnergyMW") else None
                        source = ie.find("Source").text if ie.find("Source") else None
                        flag = ie.find("Flag").text if ie.find("Flag") else None
                        rows.append({
                            "ddate": ddate_str,
                            "hour": hour_str,
                            "dinterval": interval,
                            "tiepoint_id": tie_point_id,
                            "resource_id": resource_name,
                            "resource_type": resource_type,
                            "tag": nerc_tag_id,
                            "price_type": price_type,
                            "mw": energy_mw,
                            "source": source,
                            "reason_code": flag
                        })

        # Convert the dictionary to a DataFrame
        df = pd.DataFrame(rows)

        ddate = datetime.strptime(ddate_str, "%Y-%m-%d")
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

        return df


def main(argv):
    log.info("argv : \n{}".format(argv))

    # Example:
    # python Feed_ieso_rt_engy_oprv_disp_5min.py 2026062422
    if len(argv) > 0:
        date_hour_str = argv[0]
    else:
        date_hour_str = "2026062507"

    file_name = "CNF-NEXUS_ENGYOPRVRealtimeDispatch_{}.xml".format(date_hour_str)

    custom_url = (
        "https://reports.ieso.ca/api/v1.4/files/private/NEXUS/ENGYOPRVRealtimeDispatch/"
        "{}?idp_id=ieso"
    ).format(file_name)

    log.info("Downloading custom XML from: {}".format(custom_url))

    username, password = C.get_config("ieso_acct").split(":")

    response = requests.get(
        custom_url,
        auth=(username, password),
        timeout=60
    )
    response.raise_for_status()

    log.info("Final URL: {}".format(response.url))
    log.info("HTTP status: {}".format(response.status_code))
    log.info("Content-Type: {}".format(response.headers.get("Content-Type")))
    log.info("First 300 chars: {}".format(response.text[:300]))

    # Check if downloaded content is not the expected XML report
    if "DeliveryDate" not in response.text or "DeliveryHour" not in response.text:
        raise RuntimeError(
            "Downloaded file does not look like ENGYOPRVRealtimeDispatch XML. "
            "Check username/password, URL, idp_id, and file permission."
        )

    local_file_path = os.path.join(tempfile.gettempdir(), file_name)

    with open(local_file_path, "wb") as fp:
        fp.write(response.content)

    log.info("Custom XML saved to: {}".format(local_file_path))

    fb = Feed_ieso_rt_engy_oprv_disp_5min()

    fb.input_file = local_file_path
    fb.archived_file_basename = file_name

    fb.load()

    log.info("fb: \n{}".format(fb))
    log.info("done")
    return jw_data


if __name__ == "__main__":
    C.init_logging(name=__file__)
    argv = sys.argv[1:]
    main(argv)
