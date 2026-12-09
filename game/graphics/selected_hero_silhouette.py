"""One selected exterior hero silhouette, drawn only where depth is occluded."""
from ursina.shader import Shader
from game.graphics.ursina_sprite_unlit_shader import sprite_unlit_shader

occluded_hero_shader=Shader(name='occluded_hero',language=Shader.GLSL,vertex=sprite_unlit_shader.vertex,
 fragment='''#version 140
uniform sampler2D p3d_Texture0;
in vec2 uvs;
out vec4 fragColor;
void main() {
    float a=texture(p3d_Texture0,uvs).a;
    if(a < 0.65) discard;
    fragColor=vec4(0.25,0.9,1.0,0.38);
}
''',default_input={'texture_scale':(1,1),'texture_offset':(0,0)})

class SelectedHeroSilhouette:
    def __init__(self):
        from ursina import Entity
        from panda3d.core import DepthTestAttrib,TransparencyAttrib
        self.entity=Entity(model='quad',billboard=True,double_sided=True,shader=occluded_hero_shader,enabled=False,add_to_scene_entities=False)
        self.entity.set_transparency(TransparencyAttrib.M_alpha)
        self.entity.set_attrib(DepthTestAttrib.make(DepthTestAttrib.M_greater))
        self.entity.set_depth_write(False);self.entity.set_bin('fixed',101)

    def sync(self,visual,texture):
        entity=self.entity
        if visual is None:
            entity.enabled=False;return
        position,scale,uv=visual
        entity.position=position;entity.scale=(scale,scale,1)
        entity.texture=texture;entity.texture_scale=(uv[2],uv[3])
        entity.texture_offset=(uv[0],1-uv[1]-uv[3]);entity.enabled=True

    def destroy(self):
        from ursina import destroy
        destroy(self.entity)
