"""Offline check for a legally reviewed artifact and the recorded original PDFs."""
import argparse
from pathlib import Path
from claimcheck.corpus import Corpus
from claimcheck.treatment import ReviewedGraph, verify_original_pages

parser=argparse.ArgumentParser()
parser.add_argument("--corpus",type=Path,required=True)
parser.add_argument("--artifact",type=Path,required=True)
parser.add_argument("--sha256",required=True)
parser.add_argument("--pdf-dir",type=Path,required=True,help="Directory of original PDFs named by SHA-256")
args=parser.parse_args()
graph=ReviewedGraph.load(Corpus.open(args.corpus),args.artifact,args.sha256)
count=verify_original_pages(graph,args.pdf_dir)
print(f"Validated {count} reviewer-supplied evidence relationships against original PDFs. Not a good-law certification.")
