"""Offline unclassified evidence candidates; the result cannot be mounted as reviewed."""
import argparse
import json
from pathlib import Path
from claimcheck.corpus import Corpus
from claimcheck.treatment import candidate_edges

parser=argparse.ArgumentParser()
parser.add_argument("--corpus",type=Path,required=True)
parser.add_argument("--citation",required=True,help="Normalized neutral citation (e.g. 2025 insc 1111)")
args=parser.parse_args()
print(json.dumps(candidate_edges(Corpus.open(args.corpus),args.citation),ensure_ascii=False,indent=2))
