export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=.:tests:..
for k in 1e-8 1e-5 .01; do for off in 0 -.2; do (python ../sweep.py $k $off > ../fresh/sweep_${k}_${off}.log 2>&1; echo $? > ../fresh/sweep_${k}_${off}.exit) & done; done; wait
