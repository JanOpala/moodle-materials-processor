import argparse

def extract_course_data(course_id):
    pass

if __name__ == "__main__":
    arg_parser = argparse.ArgumentParser()
    arg_parser.add_argument("course_id", help="The ID of the course to extract data from")
    args = arg_parser.parse_args()
    extract_course_data(args.course_id)