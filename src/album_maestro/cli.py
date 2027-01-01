import argparse


def main():
    parser = argparse.ArgumentParser(
        prog="album-maestro",
        description="A declarative build tool for personal music libraries",
    )
    parser.print_help()
