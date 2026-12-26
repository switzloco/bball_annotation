Shader "CampbellUnited/CelToonURP"
{
    Properties
    {
        _BaseColor ("Base Color", Color) = (1,1,1,1)
        _ShadowColor ("Shadow Tint", Color) = (0.38,0.42,0.52,1)
        _RimColor ("Rim Highlight", Color) = (1,0.95,0.8,1)
        _RimPower ("Rim Power", Range(1, 8)) = 3.5
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" "RenderPipeline"="UniversalPipeline" }
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode"="UniversalForward" }
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            struct Attributes { float4 positionOS : POSITION; float3 normalOS : NORMAL; };
            struct Varyings { float4 positionHCS : SV_POSITION; float3 normalWS : TEXCOORD0; float3 viewDirWS : TEXCOORD1; float4 shadowCoord : TEXCOORD2; };

            CBUFFER_START(UnityPerMaterial)
                float4 _BaseColor;
                float4 _ShadowColor;
                float4 _RimColor;
                float _RimPower;
            CBUFFER_END

            Varyings vert(Attributes IN)
            {
                Varyings OUT;
                VertexPositionInputs pos = GetVertexPositionInputs(IN.positionOS.xyz);
                OUT.positionHCS = pos.positionCS;
                OUT.normalWS = TransformObjectToWorldNormal(IN.normalOS);
                OUT.viewDirWS = GetWorldSpaceViewDir(pos.positionWS);
                OUT.shadowCoord = GetShadowCoord(pos);
                return OUT;
            }

            half4 frag(Varyings IN) : SV_Target
            {
                Light mainLight = GetMainLight(IN.shadowCoord);
                float3 N = normalize(IN.normalWS);
                float3 V = normalize(IN.viewDirWS);
                float ndotl = dot(N, mainLight.direction) * mainLight.shadowAttenuation;
                float band = ndotl > 0.55 ? 1.0 : (ndotl > 0.15 ? 0.72 : 0.42);
                float rim = pow(saturate(1.0 - dot(N, V)), _RimPower);
                float3 col = lerp(_BaseColor.rgb * _ShadowColor.rgb, _BaseColor.rgb, band) * mainLight.color;
                col += _RimColor.rgb * rim * 0.25;
                return half4(col, 1.0);
            }
            ENDHLSL
        }
    }
}
