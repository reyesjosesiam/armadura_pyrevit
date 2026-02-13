# -*- coding: utf-8 -*-
"""
Script de pyRevit para generar armadura de una columna estructural.
- Crea barras longitudinales en las 4 esquinas.
- Crea estribos (acero transversal) a lo largo de la altura.

Uso sugerido:
1) Ejecutar el script desde pyRevit.
2) Seleccionar una columna estructural.
3) Ingresar recubrimiento y separación de estribos en centímetros.
"""

from pyrevit import forms, revit, script
from Autodesk.Revit.DB import (
    BuiltInCategory,
    DisplayUnitType,
    FamilyInstance,
    FilteredElementCollector,
    Line,
    Structure,
    Transaction,
    UnitUtils,
    UnitTypeId,
    XYZ,
)


doc = revit.doc
uidoc = revit.uidoc
logger = script.get_logger()


def cm_to_internal(value_cm):
    """Convierte centímetros a unidades internas de Revit (pies)."""
    try:
        return UnitUtils.ConvertToInternalUnits(value_cm, UnitTypeId.Centimeters)
    except Exception:
        # Compatibilidad con APIs antiguas.
        return UnitUtils.ConvertToInternalUnits(value_cm, DisplayUnitType.DUT_CENTIMETERS)


def get_first_rebar_bar_type(document):
    rebar_types = list(
        FilteredElementCollector(document)
        .OfClass(Structure.RebarBarType)
        .ToElements()
    )
    if not rebar_types:
        raise Exception("No se encontró ningún RebarBarType en el proyecto.")
    return rebar_types[0]


def get_first_rebar_hook_type(document):
    hook_types = list(
        FilteredElementCollector(document)
        .OfClass(Structure.RebarHookType)
        .ToElements()
    )
    if not hook_types:
        return None
    return hook_types[0]


def pick_structural_column():
    selection = uidoc.Selection.GetElementIds()
    if len(selection) != 1:
        forms.alert(
            "Selecciona una sola columna estructural antes de ejecutar.",
            exitscript=True,
        )

    elem = doc.GetElement(list(selection)[0])
    if not isinstance(elem, FamilyInstance):
        forms.alert("El elemento seleccionado no es una familia de columna.", exitscript=True)

    if elem.Category is None or elem.Category.Id.IntegerValue != int(BuiltInCategory.OST_StructuralColumns):
        forms.alert("Debes seleccionar una columna estructural (OST_StructuralColumns).", exitscript=True)

    return elem


def ask_inputs():
    rec_cm = forms.ask_for_string(
        default="4.0",
        prompt="Recubrimiento (cm)",
        title="Armadura de columna",
    )
    est_cm = forms.ask_for_string(
        default="15.0",
        prompt="Separación de estribos (cm)",
        title="Armadura de columna",
    )

    if rec_cm is None or est_cm is None:
        forms.alert("Operación cancelada por el usuario.", exitscript=True)

    try:
        rec_val = float(rec_cm)
        est_val = float(est_cm)
    except Exception:
        forms.alert("Debes ingresar valores numéricos válidos.", exitscript=True)

    if rec_val <= 0 or est_val <= 0:
        forms.alert("Los valores deben ser mayores a cero.", exitscript=True)

    return cm_to_internal(rec_val), cm_to_internal(est_val)


def create_longitudinal_rebars(column, bar_type, hook_type, cover):
    """Crea 4 barras longitudinales en las esquinas del contorno de la columna."""
    bbox = column.get_BoundingBox(None)
    if not bbox:
        raise Exception("No se pudo obtener el BoundingBox de la columna.")

    x_min = bbox.Min.X + cover
    x_max = bbox.Max.X - cover
    y_min = bbox.Min.Y + cover
    y_max = bbox.Max.Y - cover
    z_min = bbox.Min.Z + cover
    z_max = bbox.Max.Z - cover

    if x_min >= x_max or y_min >= y_max or z_min >= z_max:
        raise Exception("Recubrimiento demasiado grande para la geometría de la columna.")

    corners = [
        XYZ(x_min, y_min, z_min),
        XYZ(x_max, y_min, z_min),
        XYZ(x_max, y_max, z_min),
        XYZ(x_min, y_max, z_min),
    ]

    normal = XYZ(1, 0, 0)

    for p0 in corners:
        p1 = XYZ(p0.X, p0.Y, z_max)
        curve = Line.CreateBound(p0, p1)

        Structure.Rebar.CreateFromCurves(
            doc,
            Structure.RebarStyle.Standard,
            bar_type,
            hook_type,
            hook_type,
            column,
            normal,
            [curve],
            Structure.RebarHookOrientation.Left,
            Structure.RebarHookOrientation.Right,
            True,
            True,
        )


def create_stirrups(column, bar_type, hook_type, cover, stirrup_spacing):
    """Crea estribos cerrados rectangulares a lo largo de la altura de la columna."""
    bbox = column.get_BoundingBox(None)
    if not bbox:
        raise Exception("No se pudo obtener el BoundingBox de la columna.")

    x_min = bbox.Min.X + cover
    x_max = bbox.Max.X - cover
    y_min = bbox.Min.Y + cover
    y_max = bbox.Max.Y - cover
    z_min = bbox.Min.Z + cover
    z_max = bbox.Max.Z - cover

    if x_min >= x_max or y_min >= y_max or z_min >= z_max:
        raise Exception("Recubrimiento demasiado grande para colocar estribos.")

    total_height = z_max - z_min
    count = int(total_height / stirrup_spacing) + 1

    if count < 2:
        count = 2

    normal = XYZ(0, 0, 1)

    for i in range(count):
        z = z_min + i * stirrup_spacing
        if z > z_max:
            z = z_max

        p1 = XYZ(x_min, y_min, z)
        p2 = XYZ(x_max, y_min, z)
        p3 = XYZ(x_max, y_max, z)
        p4 = XYZ(x_min, y_max, z)

        curves = [
            Line.CreateBound(p1, p2),
            Line.CreateBound(p2, p3),
            Line.CreateBound(p3, p4),
            Line.CreateBound(p4, p1),
        ]

        Structure.Rebar.CreateFromCurves(
            doc,
            Structure.RebarStyle.StirrupTie,
            bar_type,
            hook_type,
            hook_type,
            column,
            normal,
            curves,
            Structure.RebarHookOrientation.Right,
            Structure.RebarHookOrientation.Right,
            True,
            True,
        )


def main():
    column = pick_structural_column()
    cover, spacing = ask_inputs()

    bar_type = get_first_rebar_bar_type(doc)
    hook_type = get_first_rebar_hook_type(doc)

    tx = Transaction(doc, "Armadura automática de columna")
    tx.Start()
    try:
        create_longitudinal_rebars(column, bar_type, hook_type, cover)
        create_stirrups(column, bar_type, hook_type, cover, spacing)
        tx.Commit()
        forms.alert("Armadura generada correctamente (longitudinal + transversal).")
    except Exception as ex:
        logger.exception("Error al generar armadura")
        tx.RollBack()
        forms.alert("No se pudo generar la armadura:\n{}".format(ex), exitscript=True)


if __name__ == "__main__":
    main()
