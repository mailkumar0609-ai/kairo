.PHONY: demo download train test dashboard

demo:
	python scripts/make_synthetic.py --out data/raw/synthetic --n 300
	python scripts/train_baseline.py --config configs/synthetic.yaml

download:
	bash scripts/download_physionet2019.sh data/raw/physionet2019

train:
	python scripts/train_baseline.py --config configs/default.yaml

test:
	pytest -q tests

dashboard:
	streamlit run app/dashboard.py
