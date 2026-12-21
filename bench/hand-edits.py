"""What a person might do to the cottage in Blender by hand, for the bench: turn and move the armchair, delete the bedroom rug, and put
Nanny Ogg's teapot on the kitchen table. Run on the saved model; it saves the file the way a person pressing Ctrl+S would."""
import math

import bpy

chair = bpy.data.objects["Armchair"]
chair.location.x += .40
chair.rotation_euler.z += math.radians(30)
bpy.data.objects.remove(bpy.data.objects["Rug_Bedroom"], do_unlink=True)
bpy.ops.mesh.primitive_cylinder_add(radius=.08, depth=.14, location=(2.6, 2.2, .82))
bpy.context.active_object.name = "Teapot_Ogg"
bpy.ops.wm.save_mainfile()
print("HAND EDITS SAVED", bpy.data.filepath)
