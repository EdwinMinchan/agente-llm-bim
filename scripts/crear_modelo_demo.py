"""Genera un modelo IFC4 pequeño para probar el agente sin datos externos.

El modelo es deliberadamente heterogéneo: la resistencia al fuego de las puertas
se guarda de dos formas distintas (Pset estándar y Pset personalizado en español)
y los niveles tienen nombres que no coinciden literalmente con "piso 1" o "piso 2".

Uso:  python scripts/crear_modelo_demo.py [salida.ifc]
"""
from __future__ import annotations

import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.unit


def _crear(model, clase, nombre, **kw):
    return ifcopenshell.api.root.create_entity(model, ifc_class=clase, name=nombre, **kw)


def _pset(model, producto, nombre, propiedades):
    pset = ifcopenshell.api.pset.add_pset(model, product=producto, name=nombre)
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties=propiedades)


def _qto(model, producto, nombre, cantidades):
    qto = ifcopenshell.api.pset.add_qto(model, product=producto, name=nombre)
    ifcopenshell.api.pset.edit_qto(model, qto=qto, properties=cantidades)


def crear_modelo(ruta: str | Path) -> Path:
    model = ifcopenshell.api.project.create_file(version="IFC4")
    proyecto = _crear(model, "IfcProject", "Edificio de demostración")
    ifcopenshell.api.unit.assign_unit(model)

    sitio = _crear(model, "IfcSite", "Terreno")
    edificio = _crear(model, "IfcBuilding", "Bloque A")
    nivel1 = _crear(model, "IfcBuildingStorey", "Nivel 01")
    nivel2 = _crear(model, "IfcBuildingStorey", "Nivel 02")
    nivel1.Elevation = 0.0
    nivel2.Elevation = 3.2
    ifcopenshell.api.aggregate.assign_object(model, products=[sitio], relating_object=proyecto)
    ifcopenshell.api.aggregate.assign_object(model, products=[edificio], relating_object=sitio)
    ifcopenshell.api.aggregate.assign_object(
        model, products=[nivel1, nivel2], relating_object=edificio
    )

    def en_nivel(producto, nivel):
        ifcopenshell.api.spatial.assign_container(
            model, products=[producto], relating_structure=nivel
        )

    # Muros: 4 por nivel, con área lateral neta y condición de exterior.
    areas = {"Nivel 01": [18.0, 18.0, 12.5, 12.5], "Nivel 02": [18.0, 18.0, 12.5, 9.0]}
    for nivel in (nivel1, nivel2):
        for i, area in enumerate(areas[nivel.Name], start=1):
            muro = _crear(model, "IfcWall", f"Muro {nivel.Name[-2:]}-{i}")
            en_nivel(muro, nivel)
            _pset(model, muro, "Pset_WallCommon", {"IsExternal": i <= 2, "LoadBearing": i <= 2})
            _qto(model, muro, "Qto_WallBaseQuantities", {"NetSideArea": area, "Width": 0.15})

    # Losas: una por nivel.
    for nivel, area in ((nivel1, 96.0), (nivel2, 96.0)):
        losa = _crear(model, "IfcSlab", f"Losa aligerada {nivel.Name[-2:]}")
        en_nivel(losa, nivel)
        _qto(model, losa, "Qto_SlabBaseQuantities", {"NetArea": area, "Depth": 0.20})

    # Puertas del Nivel 01: 3, una con resistencia al fuego en el Pset estándar.
    for i, fuego in enumerate(["EI60", None, None], start=1):
        puerta = _crear(model, "IfcDoor", f"Puerta 01-{i}")
        puerta.OverallWidth, puerta.OverallHeight = 0.9, 2.1
        en_nivel(puerta, nivel1)
        props = {"IsExternal": i == 1}
        if fuego:
            props["FireRating"] = fuego
        _pset(model, puerta, "Pset_DoorCommon", props)

    # Puertas del Nivel 02: 4. Dos usan el Pset estándar y una, un Pset
    # personalizado en español (heterogeneidad); la cuarta no es cortafuego.
    estandar = ["EI60", "EI90", None, None]
    for i, fuego in enumerate(estandar, start=1):
        puerta = _crear(model, "IfcDoor", f"Puerta 02-{i}")
        puerta.OverallWidth, puerta.OverallHeight = (1.0 if i == 1 else 0.9), 2.1
        en_nivel(puerta, nivel2)
        props = {"IsExternal": False}
        if fuego:
            props["FireRating"] = fuego
        _pset(model, puerta, "Pset_DoorCommon", props)
        if i == 3:
            _pset(model, puerta, "Datos_Puerta", {"Resistencia al fuego": "RF-60"})

    # Ventanas: sin transmitancia térmica (sirve para probar la abstención).
    for nivel in (nivel1, nivel2):
        for i in (1, 2):
            ventana = _crear(model, "IfcWindow", f"Ventana {nivel.Name[-2:]}-{i}")
            ventana.OverallWidth, ventana.OverallHeight = 1.2, 1.5
            en_nivel(ventana, nivel)
            _pset(model, ventana, "Pset_WindowCommon", {"IsExternal": True})

    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    model.write(str(ruta))
    return ruta


if __name__ == "__main__":
    destino = sys.argv[1] if len(sys.argv) > 1 else "datos/demo.ifc"
    print(crear_modelo(destino))
