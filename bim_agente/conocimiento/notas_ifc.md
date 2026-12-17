# Notas de IFC para el agente

Cada sección es un fragmento que el recuperador puede entregar al orquestador.
Amplíe este archivo con la documentación de IFC que necesite; el formato es libre,
con una sección `##` por tema.

## Ubicación de un elemento en un nivel o piso

Un elemento pertenece a un nivel mediante la relación IfcRelContainedInSpatialStructure.
En el código use `nivel_de(elemento)` o `ue.get_container(elemento)`, que devuelve el
IfcBuildingStorey o el IfcSpace que lo contiene. Si el contenedor es un espacio, suba
con `ue.get_aggregate(espacio)` hasta llegar al nivel. Los elementos que forman parte
de un conjunto (un tramo de escalera, un panel de muro cortina) heredan la ubicación
del conjunto.

## Propiedades definidas en el tipo y en la instancia

Muchas propiedades se asignan al tipo (IfcDoorType, IfcWallType) y no a cada elemento.
`ue.get_psets(elemento)` y la función `psets(elemento)` ya combinan las propiedades de la
instancia con las heredadas del tipo. Para obtener el tipo use `ue.get_type(elemento)`.

## Propiedades estándar y personalizadas

Los conjuntos estándar empiezan con `Pset_` y las cantidades con `Qto_`. Los programas de
modelado añaden conjuntos propios con otros nombres y en otros idiomas, por ejemplo
'Dimensiones', 'Datos de identidad', 'Constraints' o 'Abmessungen'. Antes de afirmar que
un dato no existe, revise todos los conjuntos de algunos elementos de la clase y busque
nombres equivalentes al término de la consulta.

## Conteo y agregación de elementos

Para contar, recorra `model.by_type('IfcClase')`, que incluye las subclases. Filtre por
nivel y por propiedad, y guarde los GlobalId de los elementos que cumplen la condición.
Imprima el total y la lista de GlobalId: son la evidencia de la respuesta. Para sumar
cantidades, indique cuántos elementos tenían el dato y cuántos no.

## Unidades del proyecto

Las longitudes están en la unidad del proyecto, que puede ser metros o milímetros.
`uu.calculate_unit_scale(model)` devuelve el factor para convertir a metros. Indique
siempre la unidad en la respuesta.

## Vanos, puertas y muros

Una puerta o ventana ocupa un vano (IfcOpeningElement) mediante IfcRelFillsElement, y el
vano perfora el muro mediante IfcRelVoidsElement. Para saber en qué muro está una puerta:
`puerta.FillsVoids[0].RelatingOpeningElement.VoidsElements[0].RelatingBuildingElement`.
Compruebe que las listas no estén vacías.

## Espacios y sus límites

Los ambientes son IfcSpace. Su nombre descriptivo suele estar en LongName. Los elementos
que delimitan un espacio se relacionan mediante IfcRelSpaceBoundary (atributo BoundedBy
del espacio), que no todos los modelos exportan.

## Materiales y capas

`ue.get_material(elemento)` devuelve el material asociado. En muros y losas suele ser un
IfcMaterialLayerSet o IfcMaterialLayerSetUsage; las capas están en MaterialLayers, cada
una con Material.Name y LayerThickness.

## Información que no está en el modelo

Si la propiedad o la cantidad no existe en ningún conjunto de los elementos consultados,
el dato no está disponible. No lo estime ni lo deduzca del nombre del elemento: responda
con abstención e indique qué buscó y dónde.
