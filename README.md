# Madrigal HAPI server

Adapted from demo for [`hapiserver`](https://github.com/hapi-server/server-python)

Main files are:

1. `config.json` - configuration file of Madrigal-HAPI server
2. `populateMadHAPI.py` - generates data catalog and info.json records
3. `madhapi.py` - returns `/catalog`, `\info`, and `\data` responses

# Install

Installation of the Madrigal-HAPI server requires a running instance of the SQLite 
Madrigal [`server`](https://github.com/kcariglia/openmadrigal_sql.git). This server can
be installed follwing the standard Madrigal installation instructions, found [`here`](https://cedar.openmadrigal.org/docs/name/ad_install.html).

The Madrigal-HAPI server depends on [`get_HAPI_service`](https://github.com/kcariglia/openmadrigal_sql/blob/main/madroot/source/madpy/djangoMad/madweb/views.py#L2270) for the data response.

Use the following to get started with this repo:
```bash
git clone https://github.com/kcariglia/madhapi.git
cd madhapi
python -m pip install -e .
```

And make sure the madhapi/madhapi_server directory is added to your PYTHONPATH.

Once the Madrigal server and Madrigal-HAPI server are installed, use `populateMadHAPI.py` to generate the Madrigal-HAPI server catalog for a given instrument category, start time, and end time:

```python
import populateMadHAPI
import datetime
category = 14 # magnetometers
startDT = datetime.datetime(year=2000, month=1, day=1)
endDT = datetime.datetime(year=2025, month=12, day=31, hour=23, minute=59, second=59)
populateMadHAPI.generate_madhapi_hdf_catalog_by_category(category, startDT, endDT)
populateMadHAPI.generate_madhapi_catalog_json()
populateMadHAPI.generate_info_from_catalog()
```

Use the following to fix the fill values for each info record:

```bash
sed -i 's/"NaN"/null/g' *.json
```

# Run standalone server

For a standalone server, start using

```bash
hapiserver --config madhapi_server/config.json --workers 2 --host 0.0.0.0 --port 8675
# or
# hapiserver --config hapiserver_demo/config-scripts.json --workers 2 --host 0.0.0.0 --port 8675
```

# Testing

```bash
conda create -n hapiserver-python-3.12-demo python=python3.12 pip
python -m pip install -e '.[test]'
python test/test_server.py
```
