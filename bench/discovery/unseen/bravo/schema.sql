CREATE TABLE tblClinic (intClinicID INT PRIMARY KEY, strClinicCode VARCHAR(10), strClinicName NVARCHAR(60), strCity NVARCHAR(40));
CREATE TABLE tblOwner (intOwnerID INT PRIMARY KEY, strLastName NVARCHAR(40), strFirstName NVARCHAR(40), strPostCode VARCHAR(10), dtmCreated DATETIME);
CREATE TABLE tblPet (intPetID INT PRIMARY KEY, intOwnerNo INT, strPetName NVARCHAR(40), strSpecies NVARCHAR(20), dtmBirth DATE, bitDeceased BIT);
CREATE TABLE tblStaff (intStaffID INT PRIMARY KEY, strInitials VARCHAR(5), strFullName NVARCHAR(60), chrRole CHAR(1));
CREATE TABLE tblInsurer (intInsurerID INT PRIMARY KEY, strInsurerName NVARCHAR(60));
CREATE TABLE tblItemMaster (
    intItemID INT PRIMARY KEY,
    strItemCode VARCHAR(15),
    strDescription NVARCHAR(80),
    strItemGroup NVARCHAR(20),
    chrItemKind CHAR(1),
    curListPrice DECIMAL(19, 4)
);
CREATE TABLE tblConsult (
    intConsultID INT PRIMARY KEY,
    strConsultRef VARCHAR(12),
    dtmArrived DATETIME,
    dtmBilled DATETIME,
    intPatientNo INT,
    intSiteNo INT,
    intVetNo INT,
    chrConsultType CHAR(1),
    bitVoid BIT,
    curNetTotal DECIMAL(19, 4),
    curVAT DECIMAL(19, 4),
    intInsurerNo INT
);
CREATE TABLE tblConsultLine (
    intLineID INT PRIMARY KEY,
    intConsultNo INT,
    intLineSeq SMALLINT,
    intItemNo INT,
    chrLineType CHAR(1),
    decQty DECIMAL(9, 2),
    curUnitPrice DECIMAL(19, 4),
    decDiscPct DECIMAL(5, 2),
    curLineNet DECIMAL(19, 4),
    intDispensedBy INT,
    strNote NVARCHAR(200)
);
CREATE TABLE tblPayment (intPaymentID INT PRIMARY KEY, intConsultNo INT, dtmPaid DATETIME, curAmount DECIMAL(19, 4), strMethod VARCHAR(10));
