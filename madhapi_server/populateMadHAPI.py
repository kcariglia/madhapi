"""
Populate the Madrigal-HAPI server catalog, including info responses.

K Cariglia, 10/13/26
"""
# standard python imports
import os, os.path
import datetime
import json
import traceback

# third party imports
import pandas

# madrigal imports
import madrigal.metadata
import madrigal.data
import madhapi


def generate_madhapi_hdf_catalog_by_category(category, startDT, endDT):
    """
    Generates an hdf5/pandas friendly database of:
    filename: {startDT, stopDT, madParmList}
    kinst: {kindat: {startDT, stopDT, parmSet}}

    Assumes existence/installation of sqlmad metadata db.

    Parameters
    ----------
    category : int
        Instrument category (see $MADROOT/metadata/instType.txt)
    startDT : datetime.datetime
        Start datetime boundary to search for experiments
    endDT : datetime.datetime
        End datetime boundary to search for experiments
    """
    try:
        import sqlite3
        import madrigal.data
        import madrigal.metadata

        madDB = madrigal.metadata.MadrigalDB()

        os.access(os.path.join(madDB.getMetadataDir(), "metadata.db"), os.R_OK)
    except:
        raise ImportError("Need to install sqlmad first")

    # first get list of kinsts in this inst category
    query = f"SELECT kinst FROM instTab WHERE category={category}"

    try:
        connector = sqlite3.connect(os.path.join(madDB.getMetadataDir(), "metadata.db"))
        cursor = connector.cursor()

        result = cursor.execute(query)
        resList = result.fetchall()
        kinstList = [item[0] for item in resList]

        connector.close()
    except:
        traceback.print_exc()
        connector.close()

    madhapi_fname_dict = {} # fname: startDT, endDT, parmList
    madhapi_catalog_dict = {} # kinst: kindat: startDT, stopDT, parmSet
    for kinst in kinstList:
        # find data from madrigal
        madDB = madrigal.metadata.MadrigalDB()
        expFileList = madDB.getFileListFromMetadata(kinstList=[kinst],
                                                    startDate=startDT,
                                                    endDate=endDT)

        if kinst not in madhapi_catalog_dict.keys():
            madhapi_catalog_dict[kinst] = {}
        #print(f"DEBUG: expFileList is {len(expFileList)} files long")
        for thisFile in expFileList:
            thisFileName = thisFile
            metaFileName = thisFile
            #print(f"file is {thisFile}")
            #fullFileName = thisFileName.replace(madDB.getMadroot() + "/experiments", "/data/cloud1/geospace/madrigal/experiments") # madprod only
            fullFileName = thisFile
            if fullFileName not in madhapi_fname_dict.keys():
                try:
                    madFileObj = madrigal.data.MadrigalFile(thisFileName)
                    madMetaFileObj = madrigal.metadata.MadrigalMetaFile(madDB, initFile=os.path.join(os.path.dirname(metaFileName), "fileTab.txt"))
                    # found this experiment
                except:
                    # couldn't find this experiment or file, try the next
                    traceback.print_exc()
                    print(f"filename is {thisFileName}, meta dir is {os.path.dirname(metaFileName)}")
                    continue

                madParmInfo = madrigal.data.MadrigalParameters()
                thisFileStart = datetime.datetime(*madFileObj.getEarliestTime())
                thisFileEnd = datetime.datetime(*madFileObj.getLatestTime())
                # note parms are PARM CODES, not mnems
                thisFileParms = madFileObj.getMeasuredParmList()
                thisFileParms = sorted([madParmInfo.getParmMnemonic(parm).lower() for parm in thisFileParms])
                # NOW we have mnems

                madhapi_fname_dict[fullFileName] = (thisFileStart, thisFileEnd, thisFileParms)

                thisFileKindat = madMetaFileObj.getKindatByFilename(thisFileName)
                if thisFileKindat not in madhapi_catalog_dict[kinst].keys():
                    madhapi_catalog_dict[kinst][thisFileKindat] = [thisFileStart, thisFileEnd, thisFileParms]
                else:
                    # check start time
                    if thisFileStart < madhapi_catalog_dict[kinst][thisFileKindat][0]:
                        madhapi_catalog_dict[kinst][thisFileKindat][0] = thisFileStart
                    # check end time
                    if thisFileEnd > madhapi_catalog_dict[kinst][thisFileKindat][1]:
                        madhapi_catalog_dict[kinst][thisFileKindat][1] = thisFileEnd
                    # conglomerate parms
                    madhapi_catalog_dict[kinst][thisFileKindat][2] = sorted(list(set(madhapi_catalog_dict[kinst][thisFileKindat][2] + thisFileParms)))

    final_fname_dict = {
        "file" : madhapi_fname_dict.keys(),
        "start" : [madhapi_fname_dict[file][0] for file in madhapi_fname_dict.keys()],
        "end" : [madhapi_fname_dict[file][1] for file in madhapi_fname_dict.keys()],
        "parms" : [madhapi_fname_dict[file][2] for file in madhapi_fname_dict.keys()]
    }
    final_catalog_dict = {
        "kinst" : [],
        "kindat" : [],
        "start" : [],
        "end" : [],
        "parms" : []
    }
    for kinst in madhapi_catalog_dict.keys():
        for kindat in madhapi_catalog_dict[kinst].keys():
            try:
                sDT = madhapi_catalog_dict[kinst][kindat][0]
                eDT = madhapi_catalog_dict[kinst][kindat][1]
                parms = madhapi_catalog_dict[kinst][kindat][2]
                if not parms:
                    continue
                final_catalog_dict["kinst"].append(kinst)
                final_catalog_dict["kindat"].append(kindat)
                final_catalog_dict["start"].append(sDT)
                final_catalog_dict["end"].append(eDT)
                final_catalog_dict["parms"].append(parms)
            except:
                continue

    madhapi_fname_df = pandas.DataFrame(final_fname_dict)
    madhapi_catalog_df = pandas.DataFrame(final_catalog_dict)
    # ensure parm column is string
    madhapi_fname_df["parms"] = madhapi_fname_df["parms"].astype(str)
    madhapi_catalog_df["parms"] = madhapi_catalog_df["parms"].astype(str)
    madhapi_fname_df.to_hdf(os.path.join(madDB.getMetadataDir(), "madhapi.hdf5"), key="files", format="table", append=True, min_itemsize={"file":200, "parms":250})
    madhapi_catalog_df.to_hdf(os.path.join(madDB.getMetadataDir(), "madhapi.hdf5"), key="catalog", format="table", append=True, min_itemsize={"parms":250})
    print(f"done creating hdf5 catalog at {datetime.datetime.now()}")


def generate_madhapi_catalog_json():
    """
    Generate the catalog.json file for the HAPI server, reading
    from the hdf5 catalog.
    """
    madDB = madrigal.metadata.MadrigalDB()
    madInstObj = madrigal.metadata.MadrigalInstrument(madDB)
    madKindatObj = madrigal.metadata.MadrigalKindat(madDB)
    madhapi_hdf_catalog = os.path.join(madDB.getMetadataDir(), "madhapi.hdf5")
    catalogDF = pandas.read_hdf(madhapi_hdf_catalog, key="catalog") 
    filesDF = pandas.read_hdf(madhapi_hdf_catalog, key="files")
    catalogDF = catalogDF.reset_index(drop=True)
    filesDF = filesDF.reset_index(drop=True)
    #catalogDict = catalogDF.to_dict() # kinst: kindat: startDT, stopDT, parmSet
    #filesDict = filesDF.to_dict() # fname: startDT, endDT, parmList
    print(catalogDF.info())
    print(catalogDF.dtypes)
    print(filesDF.info())
    print(filesDF.dtypes)
    print(catalogDF)
    # catalog response should generate id, title, info_json
    # id is kinst_kindat, title is "{kinst.name};{kindat.name}"
    catalogJson = {
        "catalog": [],
        "status": {
            "code": 1200,
            "message": "OK request successful"
        }
    }
    for idx in range(len(catalogDF)):
        thisCatalogDict = {}
        print(f"kinst is {catalogDF["kinst"][idx]} and kindat is {catalogDF["kindat"][idx]}")
        kinst = int(catalogDF["kinst"][idx].astype(int))
        kindat = int(catalogDF["kindat"][idx].astype(int))
        sDT = str(catalogDF["start"][idx]).split()
        sDT = sDT[0] + "T" + sDT[1] +"Z"
        eDT = str(catalogDF["end"][idx]).split()
        eDT = eDT[0] + "T" + eDT[1] +"Z"
        parms = [parm.replace(" ", "") for parm in str(catalogDF["parms"][idx])[1:-1].replace("'", "").split(",")]
        try:
            kindatDesc = madKindatObj.getKindatDescription(kindat, kinst=kinst)
            if kindatDesc is None:
                # possibly no kinst_kindat combo in db. just look for kindat only
                kindatDesc = madKindatObj.getKindatDescription(kindat)
        except:
            # possibly no kinst_kindat combo in db. just look for kindat only
            kindatDesc = madKindatObj.getKindatDescription(kindat)
        try:
            thisCatalogDict["id"] = str(int(kinst)) + "_" + str(int(kindat))
            thisCatalogDict["title"] = madInstObj.getInstrumentName(kinst) + ", " + kindatDesc
            instCategory = madInstObj.getCategoryId(kinst)

            match instCategory:
                case 14:
                    # magnetometer
                    thisCatalogDict["id"] += "/mag"
                case _:
                    pass
            
            thisCatalogDict["info"] = generate_info_json(str(int(kinst)) + "_" + str(int(kindat)),
                                    sDT,
                                    eDT,
                                    parms,
                                    instCategory)
        except:
            traceback.print_exc()
            continue # tmp only
        catalogJson["catalog"].append(thisCatalogDict)

    
    thisCatalogFile = os.path.join(madhapi.MADHAPI_HOME, "catalog.json")
    with open(thisCatalogFile, "w") as f:
        json.dump(catalogJson, f, indent=4)


def generate_parm_json_headers(madParms):
    """
    Generate json for each Madrigal parameter.

    Parameters
        ----------
        madParms : list of str
            List of madrigal parameter mnemonics
    """
    # parmsList is a list of dicts containing info about a single parameter
    parmsList = []
    madParmInfo = madrigal.data.MadrigalParameters()

    # first 7 madParms are standard time parms, we will treat
    # this as a single time parameter 
    timeDict = {
        "name": "Time",
        "type": "isotime",
        "units": "UTC",
        "length": 24,
        "fill": "NaN"
    }
    parmsList.append(timeDict)

    for thisParm in madParms[7:]:
        thisParmDict = {}

        thisParmDict["name"] = thisParm

        if madParmInfo.isInteger(thisParm):
            thisParmDict["type"] = "integer"
        elif madParmInfo.isString(thisParm):
            thisParmDict["type"] = "string"
        else:
            thisParmDict["type"] = "double"

        if thisParmDict["type"] == "string":
            thisParmDict["length"] = madParmInfo.getStringLen(thisParm)
            thisParmDict["fill"] = "N/A"
        else:
            thisParmDict["fill"] = "NaN"

        thisParmDict["units"] = madParmInfo.getParmUnits(thisParm)
        thisParmDict["description"] = madParmInfo.getSimpleParmDescription(thisParm)
        # xarray for array types
        parmsList.append(thisParmDict)
        
    return(parmsList)


def generate_info_json(id, infoStart, infoStop, madParms, instCategory, format="csv"):
    """
    Generate info.json corresponding to dset id, startTime, stopTime, and madParms.

    Parameters
        ----------
        id : str
            Madrigal HAPI dataset ID
        infoStart : datetime.datetime
            Start datetime for info response
        infoStop : datetime.datetime
            End datetime for info response
        madParms : list of str
            Madrigal parameters as returned from madhapi._map_parms
        format : str
            Format of data associated with info response
    """
    # first check if info obj we want already exists. if not,
    # generate it
    thisInfoFile = os.path.join(madhapi.MADHAPI_HOME, "info") + "/" + id + ".json"
    if os.path.exists(thisInfoFile):
        return(thisInfoFile)
    
    # want to be able to get extra info needed for SPASE, use id/kinst/kindat
    kinst, kindat = madhapi._get_kinst_kindat(id)
    # madParms come in with time parms
    parmJsonList = generate_parm_json_headers(madParms)

    if instCategory == 14:
        # magnetometer; add extra parameters
        units = "nT" if "_nt" in " ".join(madParms) else "T"
        field_vector = {"name": "Field_Vector",
                    "type": "double",
                    "size": [
                    3
                    ],
                    "units": [
                    units,
                    ],
                    "coordinateSystemName": "Cartesian",
                    "vectorComponents": [
                    "x",
                    "y",
                    "z"
                    ],
                    "fill": "NaN",
                    "description": f"The vector value of the magnetic field. Combines the geodetic components {"bd_nt, be_nt, and bn_nt" if units == "nT" else "bd, be, and bn"}.",
                    "label": [
                    "X",
                    "Y",
                    "Z"]}
        parmJsonList.append(field_vector)
    
    infoStartDate = infoStart
    infoStopDate = infoStop

    madInst = madrigal.metadata.MadrigalInstrument()

    infoDict = {
        # mandatory info response attributes
        "startDate" : infoStartDate,
        "stopDate" : infoStopDate,
        "parameters" : parmJsonList,

        # optional info response attributes
        #"cadence" : what if its irregular??
        #"description" : ?????

        # instrument location from metadata [lon, lat, alt]
        "geoLocation" : [madInst.getLongitude(kinst), madInst.getLatitude(kinst)] if madInst.getAltitude(kinst) == 0 else [madInst.getLongitude(kinst), madInst.getLatitude(kinst), madInst.getAltitude(kinst)],

        #"resourceURL" : # use the w3id link? - only works at file level
        #"creationDate" : # get this from fileTab? could be out of date/inconsistent
        #"modificationDate" : # get this from fileTab metadata

        # use inst pi
        "contact" : madInst.getContactName(kinst),
        "contactID" : madInst.getContactEmail(kinst),

        # will need to play around with this one
        # "maxRequestDuration"
    }

    if instCategory == 14:
        infoDict["unitsSchema"] = "vounits1.1"

    with open(thisInfoFile, "w") as f:
        json.dump(infoDict, f, indent=4)
    return(infoDict)


def generate_info_from_catalog():
    """
    Generate hapi info.json files by iterating through catalog entries.
    """
    thisCatalogFile = os.path.join(madhapi.MADHAPI_HOME, "catalog.json")
    with open(thisCatalogFile, "r") as f:
        thisCatalog = json.load(f)

        for entry in thisCatalog["catalog"]:
            thisID = entry["id"]
            kinst, kindat = madhapi._get_kinst_kindat(thisID)
            startDT = datetime.datetime.strptime(entry["info"]["startDate"], "%Y-%m-%dT%H:%M:%SZ")
            endDT = datetime.datetime.strptime(entry["info"]["stopDate"], "%Y-%m-%dT%H:%M:%SZ")
            madParms = entry["info"]["parameters"]
            #print(f"DEBUG: madparms before: {madParms}")
            madParms = madhapi._map_parms(kinst, kindat, madParms)
            #print(f"DEBUG: madparms after: {madParms}")
            generate_info_json(thisID, startDT, endDT, madParms)
