import json
import os
import os.path
import pathlib

from scripts.documents import from_file

from .utils import PROJECT_ROOT, generate_unique_id

READ_RESUME_FROM = os.path.join(PROJECT_ROOT, "Data", "Resumes/")
SAVE_RESUME_TO = os.path.join(PROJECT_ROOT, "Data", "Processed", "Resumes/")

READ_JOB_DESCRIPTION_FROM = os.path.join(PROJECT_ROOT, "Data", "JobDescription/")
SAVE_JOB_DESCRIPTION_TO = os.path.join(
    PROJECT_ROOT, "Data", "Processed", "JobDescription/"
)


class Processor:
    def __init__(self, input_file: str, file_type: str) -> None:
        self.input_file = input_file
        self.file_type = file_type
        if file_type == "resume":
            self.input_file_name = os.path.join(READ_RESUME_FROM + self.input_file)
        elif file_type == "job_description":
            self.input_file_name = os.path.join(
                READ_JOB_DESCRIPTION_FROM + self.input_file
            )

    def process(self) -> bool:
        try:
            data_dict = self._read_data()
            self._write_json_file(data_dict)
            return True
        except ValueError, OSError:
            print("Could not process the input document.")
            return False

    def _read_data(self) -> dict:
        doc = from_file(pathlib.Path(self.input_file_name))
        return {"unique_id": generate_unique_id(), "extracted_keywords": doc.terms}

    def _write_json_file(self, data_dict: dict) -> None:
        file_name = str(
            f"{self.file_type}_" + self.input_file + data_dict["unique_id"] + ".json"
        )
        save_directory_name = None
        if self.file_type == "resume":
            save_directory_name = pathlib.Path(SAVE_RESUME_TO) / file_name
        elif self.file_type == "job_description":
            save_directory_name = pathlib.Path(SAVE_JOB_DESCRIPTION_TO) / file_name
        json_object = json.dumps(data_dict, sort_keys=True, indent=14)
        with open(save_directory_name, "w+") as outfile:
            outfile.write(json_object)
