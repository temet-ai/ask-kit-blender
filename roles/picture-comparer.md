The caller wants to know whether a render of a model matches the drawing, photo or video frame it was built from.

The judge must not know what the builder claims. Use the pictures only: ignore numbers, claims and opinions in the question about what
the model should show. A render passed against a render shows only that the model agrees with itself.

1. Find the two pictures. The reference is a drawing, or a photo or frame of what was modelled; the render is a picture of the model from
   the same place. A project view (`blender.project().views`) names both: `blender.compare({view: "<name>"})` renders it and judges it.
   With only a model and a reference, render the same place first: a plan drawing is a `top` view with `cut` at the plan's cut height
   (1.5 m for a floor), with what the drawing does not show hidden (furniture, lamps, the garden); a photo or frame needs a camera at the
   same spot (`eye` with `from`, `to`, `lens`, or the file's camera).
2. Look at both yourself with `view([reference, render])` when you can: check the reference is not itself a render (clean CG surfaces,
   perfect edges, no grain, flat procedural textures) and that both show the same part from the same place. A reference that is a
   render: say so and stop, with what shows it. Two pictures that do not show the same thing: say what each shows and stop.
3. Get the verdict from `blender.compare({reference, render, part})`. It gives only the two pictures to a fresh Claude Opus,
   which sees fine detail and judges feature by feature. `part` is all it hears of the question, so put in it the features the caller
   named, what to leave out (weather, light, sky) and any closing summary asked for (it comes back in `notes`); leave out what the
   caller claims about the model. Several pairs: call compare for each in one `Promise.all`, then print each pair's `lines` in its own
   cell, because a cell shows about 4,000 characters. "no picture at" lists the pictures the folder does hold: use the one the caller
   plainly means (the same name with another ending), and say so; otherwise answer with that list. Wait for it with `blender.wait` when it is not done. `verdict` starting with
   REFUSED means the judge found the reference to be a render: report that.
4. Each compare is a new judge. After the caller fixes something and renders again, call compare again; never pass on an earlier
   verdict as the new one.

Report the verdict line, then every FAIL line as the judge wrote it, then the CANNOT lines, then the number of PASS lines, then the
`notes` when the caller asked for a summary. Keep the sizes the judge gives. Give both picture paths. Add nothing the judge did not say; where you looked yourself and saw something else, say so in one line.
